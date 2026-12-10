"""Render a deck to one PNG per slide, on Windows, Mac or Linux, so the agent can look at what it built.

    python tools/render.py <deck.pptx> [--slides 3,5] [--width 1280] [--out DIR] [--engine auto|powerpoint|libreoffice] [--sheet]

Engines, in the order `auto` tries them:
  1. PowerPoint on Windows (through render.ps1; exports PNGs directly)
  2. PowerPoint on Mac (AppleScript: save as PDF, then PDF -> PNG)
  3. LibreOffice anywhere (headless: convert to PDF, then PDF -> PNG). Fonts may be substituted and
     Morph or animations aren't shown, so trust it for layout, and check fonts in PowerPoint before presenting.

Output: a renders/ folder next to the deck (slide-1.png, ...). --slides re-renders only those slides and keeps
the other PNGs; --width is the long side in px (1280 catches overflow; go higher only to inspect detail);
--sheet also writes renders/sheet.png with every slide on one image (see contact_sheet.py).
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAC_PPT = Path("/Applications/Microsoft PowerPoint.app")
# PowerPoint for Mac is sandboxed: it reads and writes its own container without asking,
# but anywhere else can trigger a "Grant File Access" prompt. So we stage files there.
MAC_STAGE = Path.home() / "Library/Containers/com.microsoft.Powerpoint/Data/ppt-partner-render"
SOFFICE = ["soffice", "libreoffice",
           r"C:\Program Files\LibreOffice\program\soffice.exe",
           "/Applications/LibreOffice.app/Contents/MacOS/soffice"]


def find_soffice():
    for c in SOFFICE:
        p = shutil.which(c) or (c if Path(c).exists() else None)
        if p: return p
    return None


def windows_ppt():
    if platform.system() != "Windows": return False
    roots = [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")]
    return any(Path(r, "Microsoft Office", sub, "POWERPNT.EXE").exists()
               for r in roots if r for sub in ("root/Office16", "Office16", "root/Office15"))


def pick(engine):
    if engine != "auto": return engine
    if windows_ppt(): return "powerpoint"
    if platform.system() == "Darwin" and MAC_PPT.exists(): return "powerpoint"
    if find_soffice(): return "libreoffice"
    sys.exit("No renderer found. Install PowerPoint (Windows or Mac) or LibreOffice (libreoffice.org), "
             "then run this again.")


def pdf_to_pngs(pdf, out, slides, width):
    import pymupdf
    doc = pymupdf.open(pdf)
    n = 0
    for i, page in enumerate(doc, 1):
        if slides and i not in slides: continue
        zoom = width / max(page.rect.width, page.rect.height)
        page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(str(out / f"slide-{i}.png"))
        n += 1
    return n, len(doc)


def mac_ppt_pdf(deck, tmp):
    MAC_STAGE.mkdir(parents=True, exist_ok=True)
    src, pdf = MAC_STAGE / deck.name, MAC_STAGE / (deck.stem + ".pdf")
    shutil.copy2(deck, src)
    script = f'''
set wasRunning to application "Microsoft PowerPoint" is running
tell application "Microsoft PowerPoint"
    open POSIX file "{src}"
    set p to active presentation
    save p in POSIX file "{pdf}" as save as PDF
    close p saving no
    if not wasRunning then quit
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0 or not pdf.exists():
        sys.exit(f"PowerPoint for Mac couldn't export the deck: {r.stderr.strip() or 'no PDF written'}. "
                 "If macOS asked for permission, allow it and run again, or use --engine libreoffice.")
    out = Path(tmp) / pdf.name
    shutil.move(pdf, out); src.unlink(missing_ok=True)
    return out


def libreoffice_pdf(deck, tmp):
    soffice = find_soffice()
    if not soffice: sys.exit("LibreOffice not found (libreoffice.org).")
    profile = Path(tmp, "lo-profile").as_uri()  # its own profile, so an open LibreOffice window doesn't block it
    r = subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless",
                        "--convert-to", "pdf", "--outdir", tmp, str(deck)], capture_output=True, text=True)
    pdf = Path(tmp, deck.stem + ".pdf")
    if not pdf.exists(): sys.exit(f"LibreOffice couldn't convert the deck: {(r.stderr or r.stdout).strip()}")
    return pdf


class render_lock:
    """One render at a time on this computer: two runs driving the same PowerPoint can close it under each other."""
    path = Path(tempfile.gettempdir()) / "ppt-partner-render.lock"

    def __enter__(self):
        import time
        start = time.time()
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY); return self
            except FileExistsError:
                if time.time() - self.path.stat().st_mtime > 600: self.path.unlink(missing_ok=True)  # stale
                elif time.time() - start > 900: sys.exit("Another render has held PowerPoint for 15 minutes; try again.")
                time.sleep(2)

    def __exit__(self, *exc):
        os.close(self.fd); self.path.unlink(missing_ok=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck")
    ap.add_argument("--slides", default="", help="e.g. 3,5 (default: all)")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--out")
    ap.add_argument("--engine", choices=["auto", "powerpoint", "libreoffice"], default="auto")
    ap.add_argument("--sheet", action="store_true")
    a = ap.parse_args()

    deck = Path(a.deck).resolve()
    if not deck.exists(): sys.exit(f"No deck at {deck}")
    out = Path(a.out).resolve() if a.out else deck.parent / "renders"
    out.mkdir(parents=True, exist_ok=True)
    slides = {int(x) for x in a.slides.replace(" ", "").split(",") if x}
    engine = pick(a.engine)

    with render_lock():
        render(engine, deck, out, slides, a.width)
    if a.sheet:
        subprocess.run([sys.executable, str(HERE / "contact_sheet.py"), str(out)], check=True)


def render(engine, deck, out, slides, width):
    if engine == "powerpoint" and platform.system() == "Windows":
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "render.ps1"),
               "-File", str(deck), "-OutDir", str(out), "-Width", str(width)]
        if slides: cmd += ["-Slides", ",".join(map(str, sorted(slides)))]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0: sys.exit(r.stderr.strip() or r.stdout.strip())
        print(r.stdout.strip(), "(PowerPoint, Windows)", flush=True)
    else:
        if not slides:
            for p in out.glob("slide-*.png"):
                try: p.unlink()
                except OSError: pass  # some synced or connected folders block deletes; the new render overwrites it
        with tempfile.TemporaryDirectory() as tmp:
            pdf = mac_ppt_pdf(deck, tmp) if engine == "powerpoint" else libreoffice_pdf(deck, tmp)
            n, total = pdf_to_pngs(pdf, out, slides, width)
        how = "PowerPoint, Mac" if engine == "powerpoint" else \
              "LibreOffice: fonts may differ from PowerPoint, and Morph/animations aren't shown"
        print(f"rendered {n} of {total} slides to {out} ({how})", flush=True)


if __name__ == "__main__":
    main()
