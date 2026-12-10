"""Draw rough gray-box wireframes of a whole pitch onto one PNG, for pitching a deck.

A pitch is easier to judge as a picture than as ASCII boxes, and this is much faster
than building a real deck: no PowerPoint, no styling, just titles and labeled zones.

    python tools/wireframe.py pitch.json [out.png]      # out defaults to pitch.png next to the json

pitch.json:
{
  "slides": [
    {"title": "Grove answers the question people actually ask",
     "zones": [
       {"label": "question bubble: \"What should I work on?\"", "box": [0.6, 1.7, 6, 1.1], "kind": "mock"},
       {"label": "answer panel: dated to-do, 3 items", "box": [0.6, 3.0, 12.1, 2.6], "kind": "mock"},
       {"label": "benefit band", "box": [0.6, 5.9, 12.1, 0.6], "kind": "band"}
     ],
     "note": "Drawn mockup, no screenshot. Cut: architecture detail."}
  ]
}

Boxes are [x, y, w, h] in inches on the 13.33 x 7.5 in slide, like slide_helpers.
kind: text (default), image (real picture/screenshot goes here), mock (drawn app mockup),
band (full-width strip), icon.
"""
import json
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W_IN, H_IN, PX = 13.333, 7.5, 60          # 60 px per inch -> 800 x 450 per slide
SW, SH = int(W_IN * PX), int(H_IN * PX)
GAP, COLS = 36, 2
# First font found wins: Windows, then Mac, then Linux (Cowork and similar sandboxes)
FONT = ["C:/Windows/Fonts/segoeui.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
BOLD = ["C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
STYLE = {  # fill, outline, dashed
    "text":  ("#FFFFFF", "#9AA5A8", False),
    "image": ("#E4E7E8", "#7C878A", True),
    "mock":  ("#E8F1F7", "#6E93B0", False),
    "band":  ("#D9E6E3", "#8FAFA8", False),
    "icon":  ("#EDEDED", "#9AA5A8", False),
}


def font(paths, size):
    for path in paths:
        try: return ImageFont.truetype(path, size)
        except OSError: continue
    return ImageFont.load_default(size)


def dashed_rect(d, xy, color):
    x0, y0, x1, y1 = xy
    for a, b, horiz, fixed in ((x0, x1, True, y0), (x0, x1, True, y1), (y0, y1, False, x0), (y0, y1, False, x1)):
        for s in range(int(a), int(b), 12):
            e = min(s + 7, b)
            d.line([(s, fixed), (e, fixed)] if horiz else [(fixed, s), (fixed, e)], fill=color, width=2)


def wrap(d, text, f, width):
    """Wrap text to a pixel width."""
    avg = max(1, d.textlength("abcdefghij", font=f) / 10)
    return textwrap.wrap(text, max(4, int(width / avg))) or [""]


def draw_slide(n, s):
    im = Image.new("RGB", (SW, SH), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, SW - 1, SH - 1], outline="#C5CCCE", width=2)
    d.text((0.6 * PX, 0.45 * PX), "\n".join(wrap(d, s.get("title", ""), font(BOLD, 26), SW - 1.2 * PX)[:2]),
           font=font(BOLD, 26), fill="#1F2D2B")
    small = font(FONT, 15)
    for z in s.get("zones", []):
        x, y, w, h = z["box"]
        xy = [x * PX, y * PX, (x + w) * PX, (y + h) * PX]
        fill, line, dash = STYLE.get(z.get("kind", "text"), STYLE["text"])
        d.rounded_rectangle(xy, radius=6, fill=fill, outline=None if dash else line, width=2)
        if dash:
            dashed_rect(d, xy, line)
            d.line([xy[0], xy[1], xy[2], xy[3]], fill="#C9CFD1", width=1)
            d.line([xy[0], xy[3], xy[2], xy[1]], fill="#C9CFD1", width=1)
        lines = wrap(d, z.get("label", ""), small, w * PX - 16)
        max_lines = max(1, int((h * PX - 8) // 19))
        d.text((xy[0] + 8, xy[1] + 6), "\n".join(lines[:max_lines]), font=small, fill="#34403E", spacing=3)
    d.text((SW - 40, SH - 26), str(n), font=small, fill="#9AA5A8")
    return im


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".png")
    slides = json.loads(src.read_text(encoding="utf-8"))["slides"]
    note_f = font(FONT, 16)
    note_h = 70
    rows = (len(slides) + COLS - 1) // COLS
    cols = min(COLS, len(slides))
    sheet = Image.new("RGB", (GAP + cols * (SW + GAP), GAP + rows * (SH + note_h + GAP)), "#F4F5F5")
    d = ImageDraw.Draw(sheet)
    for i, s in enumerate(slides):
        cx, cy = GAP + (i % COLS) * (SW + GAP), GAP + (i // COLS) * (SH + note_h + GAP)
        sheet.paste(draw_slide(i + 1, s), (cx, cy))
        if s.get("note"):
            d.text((cx + 4, cy + SH + 8), "\n".join(wrap(d, s["note"], note_f, SW - 8)[:3]), font=note_f, fill="#5C6B69")
    sheet.save(out)
    print(f"wireframe of {len(slides)} slide(s) -> {out}")


if __name__ == "__main__":
    main()
