"""Index the user's own decks so the agent can look at them cheaply, every time.

    python tools/library.py            # index every deck in <workspace>/my-examples/, past-decks/ and accepted/ that's new or changed

For each deck it writes <workspace>/.library/<deck name>/: sheet.png (every slide on one image), the slide
PNGs, and index.md (per slide: title, words, pictures, whether it has a background image or a full-slide
picture). .library/INDEX.md lists every deck. Decks already indexed and unchanged are
skipped, so running it before each deck costs almost nothing. Read INDEX.md, then look at the sheets.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit_paths import workspace  # noqa: E402

from pptx import Presentation  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu  # noqa: E402


def walk(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type == 6: yield from walk(sh.shapes)


def describe(deck):
    prs = Presentation(str(deck))
    W, H = prs.slide_width, prs.slide_height
    rows = []
    for i, s in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text.strip() for sh in walk(s.shapes) if sh.has_text_frame and sh.text_frame.text.strip()]
        pics = [sh for sh in walk(s.shapes) if sh.shape_type == 13]
        full = any(p.width and p.width >= W * 0.8 and p.height >= H * 0.8 for p in pics)
        bg = s._element.cSld.find(qn("p:bg")) is not None and s._element.cSld.find(qn("p:bg")).find(".//" + qn("a:blip")) is not None
        title = (texts[0].replace("\n", " ")[:70] if texts else "(no text)")
        if s._element.get("show") == "0": title = "HIDDEN, not a reference: " + title
        words = sum(len(t.split()) for t in texts)
        flags = ", ".join(f for f, on in (("background image", bg), ("full-slide picture", full)) if on)
        rows.append(f"| {i} | {title} | {words} | {len(pics)} | {flags} | {s.slide_layout.name} |")
    return len(prs.slides), rows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ws = workspace()
    if ws is None: sys.exit("No workspace yet; run setup first.")
    lib = ws / ".library"
    lib.mkdir(parents=True, exist_ok=True)
    stamps_path = lib / "stamps.json"
    stamps = json.loads(stamps_path.read_text(encoding="utf-8")) if stamps_path.exists() else {}
    decks = sorted(p for folder in ("my-examples", "past-decks", "accepted") if (ws / folder).exists()
                   for p in (ws / folder).rglob("*.pptx") if not p.name.startswith("~$"))
    lines = ["# Your deck library", "", "Look at a deck's `sheet.png` before building: layouts, visual devices, images, "
             "backgrounds and ideas to reuse. Copy a slide with `tools/slide_copy.py`. Decks in my-examples/ are the user's best "
             "slides: copy those first. Hidden slides are never a reference.", "",
             "| Deck | Slides | Folder |", "|---|---|---|"]
    for deck in decks:
        rel = deck.relative_to(ws)
        out = lib / rel.with_suffix("").as_posix().replace("/", " - ")
        key, mtime = rel.as_posix(), deck.stat().st_mtime
        n = None
        if stamps.get(key) != mtime or not (out / "sheet.png").exists():
            out.mkdir(parents=True, exist_ok=True)
            n, rows = describe(deck)
            (out / "index.md").write_text(
                f"# {deck.name}\n\n| # | First text | Words | Pictures | Background | Layout |\n|---|---|---|---|---|---|\n"
                + "\n".join(rows) + "\n", encoding="utf-8")
            r = subprocess.run([sys.executable, str(HERE / "render.py"), str(deck), "--out", str(out), "--width", "800", "--sheet"],
                               capture_output=True, text=True, encoding="utf-8")
            print(f"indexed {key}: {n} slides" + ("" if r.returncode == 0 else f" (render failed: {(r.stderr or r.stdout).strip()[:120]})"))
            if r.returncode == 0: stamps[key] = mtime
        if n is None: n = len(Presentation(str(deck)).slides)
        lines.append(f"| {key} | {n} | `.library/{out.name}/` |")
    (lib / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    stamps_path.write_text(json.dumps(stamps, indent=1), encoding="utf-8")
    print(f"{len(decks)} deck(s) in {lib / 'INDEX.md'}")


if __name__ == "__main__":
    main()
