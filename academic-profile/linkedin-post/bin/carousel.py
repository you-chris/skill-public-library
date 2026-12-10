"""Build a LinkedIn document-post PDF (the swipeable slideshow) from a draft's photos.

Usage: python carousel.py "<draft.md>"   -> writes "<draft stem> - carousel.pdf" beside the draft.
Every photo becomes one 1920x1080 page; images that aren't 16:9 are centered on a fill sampled
from their top-left corner. Post it with "Add a document", not "Add media".
"""
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from preview import photo_paths  # noqa: E402

W, H = 1920, 1080


def page(p: Path) -> Image.Image:
    im = Image.open(p).convert("RGB")
    s = min(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    if im.size == (W, H):
        return im
    bg = Image.new("RGB", (W, H), Image.open(p).convert("RGB").getpixel((5, 5)))
    bg.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    return bg


def main():
    draft = Path(sys.argv[1])
    paths = photo_paths(draft.read_text(encoding="utf-8"))
    if not paths:
        sys.exit("No photos: in the draft's frontmatter.")
    pages = [page(p) for p in paths]
    out = draft.with_name(draft.stem + " - carousel.pdf")
    pages[0].save(out, save_all=True, append_images=pages[1:], resolution=144)
    print(out)


if __name__ == "__main__":
    main()
