"""Tile a deck's renders into one numbered contact sheet, so a whole-deck look costs one image.

Viewing one slide PNG costs about as many tokens as viewing the whole sheet, so look at the
sheet for the overall pass (balance, rhythm, consistency, anything obviously broken), then
open single slides only where something needs a closer look.

    python tools/contact_sheet.py <renders folder> [out.png]   # out defaults to <renders>/sheet.png
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TILE_W, GAP, LABEL = 400, 8, 20
FONTS = ["C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size):
    for f in FONTS:
        try: return ImageFont.truetype(f, size)
        except OSError: continue
    return ImageFont.load_default(size)


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    folder = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else folder / "sheet.png"
    pngs = sorted(folder.glob("slide-*.png"), key=lambda p: int(re.findall(r"\d+", p.stem)[0]))
    if not pngs:
        print(f"no slide-*.png in {folder}"); sys.exit(1)
    first = Image.open(pngs[0])
    tile_h = int(TILE_W * first.height / first.width)
    cols = 4 if len(pngs) > 9 else 3 if len(pngs) > 4 else max(1, len(pngs))
    rows = -(-len(pngs) // cols)
    sheet = Image.new("RGB", (cols * (TILE_W + GAP) + GAP, rows * (tile_h + LABEL + GAP) + GAP), "#D0D4D6")
    d, f = ImageDraw.Draw(sheet), font(14)
    for i, p in enumerate(pngs):
        x = GAP + (i % cols) * (TILE_W + GAP)
        y = GAP + (i // cols) * (tile_h + LABEL + GAP)
        d.text((x, y), p.stem.replace("slide-", "Slide "), fill="#1F2D2B", font=f)
        sheet.paste(Image.open(p).convert("RGB").resize((TILE_W, tile_h)), (x, y + LABEL))
    sheet.save(out)
    print(f"{len(pngs)} slides -> {out}")


if __name__ == "__main__":
    main()
