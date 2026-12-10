"""Protect the user's hand edits and lint a deck.

People edit decks by hand between build rounds, and build.py regenerates every
slide, so a blind rebuild erases their work. This script makes the check cheap.

    python tools/deck_guard.py check   <deck.pptx>   # edited since the last build? what changed?
    python tools/deck_guard.py backup  <deck.pptx> [--user-edits]
                                                     # copy to archive/<talk>/<YYYY-MM-DD HHMM>.pptx
    python tools/deck_guard.py stamp   <deck.pptx>   # record "this is what I built" after a build
    python tools/deck_guard.py lint    <deck.pptx>   # small fonts, off-slide shapes, likely overflow
    python tools/deck_guard.py diff    <a.pptx> <b.pptx>
    python tools/deck_guard.py inventory <deck.pptx> [--slide N]   # text and pictures; --slide for one slide
    python tools/deck_guard.py scrub   <deck.pptx> [--title "..."]  # strip hidden history before handing a deck over

Backups go to <workspace>/archive/<talk>/ for a deck in <workspace>/working/<talk>/, else
to an _archive folder beside the deck. Only the newest `keep_backups` (settings.json,
default 3) plain backups are kept. Pass --user-edits when `check` said EDITED: those
snapshots ("... user-edits.pptx") are never pruned, since they record the user's own work.

`scrub` removes what travels inside a .pptx without showing on any slide: co-authoring history
(with editors' email addresses), SharePoint metadata, comment-author lists, the preview thumbnail,
the extended properties (company, old slide titles) and the author fields, and sets the title. A deck
copied from another deck carries all of these, so scrub before every hand-over. The slides don't change.

`stamp` keeps a copy of the built deck at archive/<talk>/last-build.pptx so a later
`check` can say exactly which text and pictures the user added or changed.
"""
import hashlib
import re
import zipfile
import math
import shutil
import sys
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

from kit_paths import settings, workspace

MIN_PT = settings()["min_pt"]  # smallest size meant to be read


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def archive_dir(deck):
    """<workspace>/archive/<talk>/ for a deck in <workspace>/working/<talk>/, else an _archive folder beside it."""
    deck = Path(deck).resolve()
    ws = workspace()
    try:
        rel = deck.relative_to(ws.resolve() / "working")
        d = ws / "archive" / rel.parts[0]
    except (AttributeError, ValueError):  # no workspace yet, or a deck outside it
        d = deck.parent / "_archive"
    d.mkdir(parents=True, exist_ok=True)
    return d


def prune(folder, keep):
    """Delete all but the newest `keep` plain timestamped backups (user-edit snapshots stay)."""
    if keep <= 0: return []
    plain = sorted(p for p in folder.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9][0-9][0-9].pptx"))
    gone = plain[:-keep]
    for p in gone: p.unlink()
    return gone


def inches(v): return round(Emu(v).inches, 2) if v is not None else None


def walk(shapes):
    for sh in shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(sh.shapes)
        else:
            yield sh


def inventory(path):
    """[{slide, texts: [...], pictures: {hash: (x, y)}, notes}] for each slide."""
    prs = Presentation(path)
    out = []
    for i, s in enumerate(prs.slides, 1):
        texts, pics, names = [], {}, []
        for sh in walk(s.shapes):
            if sh.has_text_frame and sh.text_frame.text.strip():
                texts.append(sh.text_frame.text.strip())
            names.append(sh.name)
            if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try: h = hashlib.sha1(sh.image.blob).hexdigest()[:10]
                except ValueError: h = f"linked:{sh.name}"  # linked, not embedded
                pics[h] = (inches(sh.left), inches(sh.top))
        notes = s.notes_slide.notes_text_frame.text.strip() if s.has_notes_slide else ""
        out.append({"slide": i, "texts": texts, "pictures": pics, "notes": notes, "names": names})
    return out


def diff(a, b):
    """Human-readable changes going from deck a to deck b."""
    A, B = inventory(a), inventory(b)
    lines = []
    if len(A) != len(B):
        lines.append(f"slide count {len(A)} -> {len(B)}")
    for i in range(max(len(A), len(B))):
        sa = A[i] if i < len(A) else {"texts": [], "pictures": {}, "notes": ""}
        sb = B[i] if i < len(B) else {"texts": [], "pictures": {}, "notes": ""}
        n = i + 1
        for t in sb["texts"]:
            if t not in sa["texts"]: lines.append(f"slide {n}: text added/changed: {t[:90]!r}")
        for t in sa["texts"]:
            if t not in sb["texts"]: lines.append(f"slide {n}: text removed/changed: {t[:90]!r}")
        for h, pos in sb["pictures"].items():
            if h not in sa["pictures"]: lines.append(f"slide {n}: picture added at {pos} in (image {h})")
        for h in sa["pictures"]:
            if h not in sb["pictures"]: lines.append(f"slide {n}: picture removed (image {h})")
        if sa["notes"] != sb["notes"]: lines.append(f"slide {n}: speaker notes changed")
    return lines


def near_misses(slide, lo=0.02, hi=0.12):
    """Top-level shapes whose left, right, top or bottom edges are almost but not exactly lined up:
    the usual sign of a layout placed by eye instead of from a grid."""
    # Only sibling cards: drawn shapes (not text boxes, pictures or lines) at least 0.6 in on a side, of similar
    # size. Text and icons set inside a card are offset on purpose and would only add noise.
    shapes = [sh for sh in slide.shapes if sh.shape_type == 1 and sh.width and sh.height
              and inches(sh.width) >= 0.6 and inches(sh.height) >= 0.6]
    def similar(x, y): return abs(x - y) <= 0.15 * max(x, y)
    out, seen = [], set()
    for k, f in (("left", lambda s: s.left), ("right", lambda s: s.left + s.width),
                 ("top", lambda s: s.top), ("bottom", lambda s: s.top + s.height)):
        vals = sorted(((inches(f(sh)), sh.name, sh) for sh in shapes), key=lambda v: v[0])
        for (a, na, sa), (b, nb, sb) in zip(vals, vals[1:]):
            if sa.auto_shape_type != sb.auto_shape_type: continue
            size_ok = similar(sa.width, sb.width) if k in ("left", "right") else similar(sa.height, sb.height)
            if size_ok and lo <= b - a <= hi and (k, na, nb) not in seen:
                seen.add((k, na, nb)); out.append(f"{k} edges of '{na}' ({a}) and '{nb}' ({b}) almost line up")
    if len(out) > 6: out = out[:6] + [f"...and {len(out) - 6} more near-misses"]
    return out


def lint(path):
    """Cheap checks the render should confirm: tiny text, shapes off the slide, likely overflow, edges that almost line up."""
    prs = Presentation(path)
    W, H = inches(prs.slide_width), inches(prs.slide_height)
    issues = []
    for i, s in enumerate(prs.slides, 1):
        small = []  # grouped per slide: many small labels usually means a deliberate mock-up
        for sh in walk(s.shapes):
            if sh.left is None: continue
            x, y, w, h = inches(sh.left), inches(sh.top), inches(sh.width), inches(sh.height)
            full_bleed = w >= W * 0.95 and h >= H * 0.95
            if not full_bleed and (x < -0.1 or y < -0.1 or x + w > W + 0.1 or y + h > H + 0.1):
                issues.append(f"slide {i}: '{sh.name}' runs off the slide ({x},{y} {w}x{h} in)")
            if not sh.has_text_frame or not sh.text_frame.text.strip(): continue
            sizes, est_h = [], 0.0
            for p in sh.text_frame.paragraphs:
                pt = next((r.font.size.pt for r in p.runs if r.font.size), None) or 18
                sizes.append(pt)
                # ~0.5 em per character is rough for Calibri/Aptos; good enough to flag suspects
                chars_per_line = max(1, w * 72 / (pt * 0.5))
                est_h += max(1, math.ceil(len(p.text) / chars_per_line)) * pt * 1.2 / 72
            if min(sizes) < MIN_PT:
                small.append((min(sizes), sh.text_frame.text.strip()[:40]))
            if est_h > h * 1.15 + 0.1:
                issues.append(f"slide {i}: '{sh.name}' may overflow (needs ~{est_h:.1f} in, box is {h} in): "
                              f"{sh.text_frame.text.strip()[:50]!r}")
        issues += [f"slide {i}: {m}" for m in near_misses(s)]
        if small:
            eg = ", ".join(repr(t) for _, t in small[:3])
            issues.append(f"slide {i}: {len(small)} text box(es) under {MIN_PT} pt (smallest "
                          f"{min(p for p, _ in small):g} pt), e.g. {eg}. Fine inside a mock screenshot; "
                          f"otherwise enlarge.")
    return issues


HIDDEN = re.compile(r"^(ppt/changesInfos/|ppt/revisionInfo\.xml$|customXml/|docProps/thumbnail\.|docProps/app\.xml$"
                    r"|docProps/custom\.xml$|ppt/commentAuthors\.xml$|ppt/authors\.xml$)")


def scrub(deck, title=None):
    """Rewrite the deck without hidden history and metadata; returns the parts removed."""
    deck = Path(deck)
    zin = zipfile.ZipFile(deck)
    names = zin.namelist()
    has_comments = any(n.startswith(("ppt/comments/", "ppt/comments")) and n.endswith(".xml") for n in names)
    drop = {n for n in names if HIDDEN.match(n)
            and not (has_comments and n in ("ppt/commentAuthors.xml", "ppt/authors.xml"))}
    title = title or deck.stem
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    tmp = deck.with_name(deck.name + ".scrub")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            n = item.filename
            if n in drop: continue
            data = zin.read(n)
            if n.endswith(".rels") or n == "[Content_Types].xml":
                text = data.decode("utf-8")
                for d in drop:  # relationships and content-type overrides that point at a dropped part
                    leaf = re.escape(d.split("/")[-1])
                    text = re.sub(r'<Relationship [^>]*Target="[^"]*' + leaf + r'"[^>]*/>', "", text)
                    text = re.sub(r'<Override [^>]*PartName="/' + re.escape(d) + r'"[^>]*/>', "", text)
                data = text.encode("utf-8")
            elif n == "docProps/core.xml":
                text = data.decode("utf-8")
                for tag in ("dc:creator", "cp:lastModifiedBy", "cp:keywords", "dc:description", "dc:subject", "cp:category"):
                    text = re.sub(rf"<{tag}>.*?</{tag}>", f"<{tag}></{tag}>", text, flags=re.S)
                if "<dc:title>" in text: text = re.sub(r"<dc:title>.*?</dc:title>", f"<dc:title>{esc(title)}</dc:title>", text, flags=re.S)
                elif "<dc:title/>" in text: text = text.replace("<dc:title/>", f"<dc:title>{esc(title)}</dc:title>")
                else: text = text.replace("</cp:coreProperties>", f"<dc:title>{esc(title)}</dc:title></cp:coreProperties>")
                data = text.encode("utf-8")
            zout.writestr(item, data)
    zin.close()
    tmp.replace(deck)
    return sorted(drop)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252 and choke on arrows etc.
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    cmd, deck = sys.argv[1], Path(sys.argv[2])
    if cmd == "diff":
        print("\n".join(diff(deck, sys.argv[3])) or "no differences"); return
    if not deck.exists():
        print(f"no deck at {deck} (nothing to protect yet)"); return
    if cmd == "backup":
        a = archive_dir(deck)
        tag = " user-edits" if "--user-edits" in sys.argv else ""
        dst = a / f"{datetime.now():%Y-%m-%d %H%M}{tag}.pptx"
        shutil.copy2(deck, dst); print(f"backed up to {dst}")
        gone = prune(a, int(settings()["keep_backups"]))
        if gone: print(f"pruned {len(gone)} older backup(s); keeping the newest {settings()['keep_backups']}")
    elif cmd == "stamp":
        a = archive_dir(deck)
        shutil.copy2(deck, a / "last-build.pptx")
        (a / "last-build.sha256").write_text(sha(deck))
        print(f"stamped {deck.name}")
    elif cmd == "check":
        a = archive_dir(deck)
        stamp = a / "last-build.sha256"
        if not stamp.exists():
            print("NO STAMP: can't tell whether the user edited this deck. Treat it as edited: "
                  "back it up, and compare it against your build output with `diff` before replacing it.")
        elif stamp.read_text().strip() == sha(deck):
            print("UNCHANGED since the last build. Safe to rebuild (still back up first).")
        else:
            print("EDITED since the last build. Carry these into build.py before rebuilding:")
            print("\n".join("  " + l for l in diff(a / "last-build.pptx", deck)) or "  (binary change only: formatting or positions)")
    elif cmd == "scrub":
        title = sys.argv[sys.argv.index("--title") + 1] if "--title" in sys.argv else None
        gone = scrub(deck, title)
        print(f"scrubbed {deck.name}: removed {len(gone)} hidden part(s)" + (f" ({', '.join(sorted({g.split('/')[1] if '/' in g else g for g in gone}))})" if gone else ""))
    elif cmd == "lint":
        print("\n".join(lint(deck)) or "lint clean (still look at the renders)")
    elif cmd == "inventory":
        only = int(sys.argv[sys.argv.index("--slide") + 1]) if "--slide" in sys.argv else None
        for s in inventory(deck):
            if only and s["slide"] != only: continue
            print(f"--- slide {s['slide']}: {len(s['texts'])} text, {len(s['pictures'])} pictures")
            print("    shapes:", ", ".join(s["names"]))
            for t in s["texts"]: print("   ", t[:100].replace("\n", " / "))
    else:
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main()
