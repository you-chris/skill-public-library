"""Write the user's setup answers: create (or update) the workspace, settings.json, style.md and ~/.ppt-partner.json.

The agent runs the interview (setup/README.md) and then calls this once with the answers, so the file work is
the same every time and costs no tokens.

    python setup/setup_workspace.py --workspace "<folder>" --preset balanced --looks chris
        [--template "<.potx/.pptx>" ...] [--good "<deck or folder>" ...] [--import "<deck or folder>" ...]
        [--footer "<image>"] [--pitch text|wireframe] [--revisions in-place|new-file] [--keep-backups 3]
        [--cleanup ask|auto|never] [--writing-guide "<skill name or file>"] [--update]

--template copies the user's own template(s) into templates/ and adds each as a look (the first one becomes the
  default look, ahead of "chris").
--good copies their best slides or decks into my-examples/: the kit copies those layouts first, before Chris's examples.
--import copies other past decks (good or rough) into past-decks/, where the kit learns from them loosely and can
  revise any of them on request.
--footer copies an image (their name, logo or org) into images/ and draws it on the Chris look.

New setup: copies setup/workspace-starter/ to the folder (refuses if it already holds a workspace).
style.md = the preset + the Writing section (setup/writing-chris.md) + "Things I've corrected before".
--update: keeps every answer not passed; if the preset changes, swaps style.md's preset sections but keeps
its Writing section and corrections list. PPT_PARTNER_POINTER overrides ~/.ppt-partner.json (for testing).
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT / "tools"))
from kit_paths import DEFAULTS  # noqa: E402

PRESETS = ("minimal-text", "balanced", "text-heavy")
LOOKS = ("chris", "own")
CORRECTIONS = "## Things I've corrected before"


WRITING = "## Writing"


def sections(text):
    """{heading or "": text} in order, split on '## ' headings."""
    out, key = {}, ""
    for line in text.splitlines(keepends=True):
        if line.startswith("## "): key = line.strip()
        out[key] = out.get(key, "") + line
    return out


def compose(preset_text, old_style=None):
    """style.md = the preset, then the Writing section, then the corrections list.
    With an old style.md, its Writing section and corrections list carry over."""
    new = sections(preset_text)
    writing = (KIT / "setup" / "writing-chris.md").read_text(encoding="utf-8")
    corrections = new.pop(CORRECTIONS, CORRECTIONS + "\n")
    if old_style:
        old = sections(old_style)
        writing = old.get(WRITING, writing)
        corrections = old.get(CORRECTIONS, corrections)
    body = "".join(v for k, v in new.items() if k != WRITING).rstrip() + "\n\n"
    return body + writing.rstrip() + "\n\n" + corrections


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--preset", choices=PRESETS)
    ap.add_argument("--looks", help="comma-separated: chris, own (templates are added with --template)")
    ap.add_argument("--template", dest="templates", action="append", default=[], help="the user's own .potx/.pptx template")
    ap.add_argument("--good", dest="goods", action="append", default=[], help="their best slides: a deck or a folder of them")
    ap.add_argument("--import", dest="imports", action="append", default=[], help="a past deck or a folder of them")
    ap.add_argument("--footer", help="an image to draw at the bottom of slides on the Chris look")
    ap.add_argument("--pitch", choices=("text", "wireframe"))
    ap.add_argument("--revisions", choices=("in-place", "new-file"))
    ap.add_argument("--keep-backups", type=int)
    ap.add_argument("--cleanup", choices=("ask", "auto", "never"))
    ap.add_argument("--writing-guide")
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args()

    ws = Path(os.path.expanduser(a.workspace)).resolve()
    looks = [x.strip() for x in a.looks.split(",") if x.strip()] if a.looks else None
    for look in looks or []:
        if look not in LOOKS and not Path(look).expanduser().exists():
            sys.exit(f"look {look!r} is neither {', '.join(LOOKS)} nor an existing file")
    def collect(sources, what):
        out = []
        for src in sources:
            src = Path(os.path.expanduser(src))
            if not src.exists(): sys.exit(f"nothing to copy at {src}")
            found = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.suffix.lower() in (".pptx", ".potx"))
            out += [p for p in found if not p.name.startswith("~$")]  # skip PowerPoint lock files
        if sources and not out: sys.exit(f"no .pptx or .potx files found for {what}")
        return out
    decks, goods, templates = collect(a.imports, "--import"), collect(a.goods, "--good"), collect(a.templates, "--template")
    if a.footer and not Path(a.footer).expanduser().is_file(): sys.exit(f"no footer image at {a.footer}")
    settings_path = ws / "settings.json"

    if a.update:
        if not settings_path.exists(): sys.exit(f"no workspace at {ws} to update; run without --update")
        settings = {**DEFAULTS, **json.loads(settings_path.read_text(encoding="utf-8"))}
        old_preset = settings.get("preset")
    else:
        if settings_path.exists():
            sys.exit(f"{ws} already holds a workspace; use --update to change its settings")
        if ws.exists() and any(ws.iterdir()):
            sys.exit(f"{ws} isn't empty; pick an empty or new folder")
        shutil.copytree(KIT / "setup" / "workspace-starter", ws, dirs_exist_ok=True)
        settings, old_preset = dict(DEFAULTS), None

    if templates:
        (ws / "templates").mkdir(parents=True, exist_ok=True)
        copied = []
        for tp in templates:
            shutil.copy2(tp, ws / "templates" / tp.name); copied.append(str(ws / "templates" / tp.name))
        base = looks if looks is not None else ([l for l in settings.get("looks", []) if l in LOOKS] if a.update else [])
        looks = copied + [l for l in base if l not in copied]
        print(f"copied {len(templates)} template(s) into {ws / 'templates'}")
    if (decks or goods) and looks is not None and "own" not in looks: looks.append("own")
    footer = None
    if a.footer:
        src = Path(a.footer).expanduser(); (ws / "images").mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, ws / "images" / src.name); footer = str(ws / "images" / src.name)
    for key, val in (("preset", a.preset), ("looks", looks), ("revisions", a.revisions), ("keep_backups", a.keep_backups),
                     ("cleanup", a.cleanup), ("writing_guide", a.writing_guide), ("footer", footer), ("pitch", a.pitch)):
        if val is not None: settings[key] = val
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

    style_path = ws / "style.md"
    preset_text = (KIT / "setup" / "presets" / f"{settings['preset']}.md").read_text(encoding="utf-8")
    if style_path.exists():
        if settings["preset"] != old_preset:
            style_path.write_text(compose(preset_text, style_path.read_text(encoding="utf-8")), encoding="utf-8")
            print(f"style.md switched to the {settings['preset']} preset; Writing section and corrections kept")
    else:
        style_path.write_text(compose(preset_text), encoding="utf-8")

    from kit_paths import POINTER as pointer
    pointer.write_text(json.dumps({"kit": str(KIT), "workspace": str(ws)}, indent=2) + "\n", encoding="utf-8")

    for found, folder in ((goods, "my-examples"), (decks, "past-decks")):
        if not found: continue
        lib = ws / folder
        lib.mkdir(parents=True, exist_ok=True)
        for d in found: shutil.copy2(d, lib / d.name)
        print(f"copied {len(found)} deck(s) into {lib}")
    print(f"workspace: {ws}")
    print(f"settings:  {json.dumps(settings)}")
    print(f"pointer:   {pointer}")


if __name__ == "__main__":
    main()
