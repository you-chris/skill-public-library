"""Check that this computer can run ppt-partner, and say how to fix anything missing.

    python tools/doctor.py

Checks Python, the packages in requirements.txt, a renderer (PowerPoint on Windows or Mac, else LibreOffice),
the kit's own files, and, once setup has run, the workspace. Prints one line per check; exits 1 if something
the kit needs is missing.
"""
import importlib
import json
import platform
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit_paths import KIT, POINTER, workspace  # noqa: E402

PACKAGES = [("pptx", "python-pptx", None), ("PIL", "Pillow", (10, 1)), ("pymupdf", "pymupdf", None)]
results = []


def check(ok, what, fix="", needed=True):
    results.append((ok, needed))
    print(f"  {'OK  ' if ok else ('MISSING' if needed else 'note')}  {what}" + ("" if ok or not fix else f"\n           -> {fix}"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"ppt-partner doctor  ({platform.system()} {platform.release()}, kit at {KIT})")

    v = sys.version_info
    check(v >= (3, 10), f"Python {v.major}.{v.minor}", "Install Python 3.10 or newer from python.org")

    missing = []
    for mod, pkg, min_ver in PACKAGES:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", getattr(m, "VersionBind", ""))
            ok = True
            if min_ver and ver:
                ok = tuple(int(x) for x in str(ver).split(".")[:2]) >= min_ver
            check(ok, f"{pkg} {ver}".strip(), f"pip install --upgrade {pkg}")
            if not ok: missing.append(pkg)
        except ImportError:
            check(False, pkg, "see below"); missing.append(pkg)
    if missing:
        print(f"           -> pip install -r \"{KIT / 'requirements.txt'}\"")

    import render
    engine = None
    if render.windows_ppt(): engine = "PowerPoint (Windows)"
    elif platform.system() == "Darwin" and render.MAC_PPT.exists(): engine = "PowerPoint (Mac)"
    elif render.find_soffice(): engine = "LibreOffice"
    check(engine is not None, f"renderer: {engine or 'none found'}",
          "Install PowerPoint, or LibreOffice from libreoffice.org; without one the kit can't look at its slides")
    if engine == "LibreOffice":
        check(False, "LibreOffice substitutes some fonts and doesn't show Morph; layout checks still work", needed=False)

    for rel in ("KIT.md", "SKILL.md", "setup/workspace-starter", "setup/patterns.md", "icons/lucide/svg", "examples"):
        check((KIT / rel).exists(), f"kit file {rel}", "The kit folder is incomplete; copy it again")

    ws = workspace()
    if ws is None:
        check(False, f"workspace not set up yet ({POINTER} missing)", "Ask your agent to \"set up ppt-partner\"", needed=False)
    else:
        ok = ws.exists()
        if ok:
            try:
                with tempfile.NamedTemporaryFile(dir=ws, delete=True): pass
            except OSError:
                ok = False
        check(ok, f"workspace {ws} (exists and writable)", "Run setup again, or fix the folder's permissions")
        for f in ("settings.json", "style.md"):
            check((ws / f).exists(), f"workspace {f}", "Run setup again (\"change my ppt-partner settings\")")
        if (ws / "settings.json").exists():
            try: json.loads((ws / "settings.json").read_text(encoding="utf-8"))
            except ValueError: check(False, "settings.json is valid JSON", "Fix the file or run setup again")

    bad = [ok for ok, needed in results if needed and not ok]
    print("\nAll set." if not bad else f"\n{len(bad)} thing(s) to fix before building decks.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
