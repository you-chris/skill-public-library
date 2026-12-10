"""Building blocks for python-pptx decks, lifted from Chris You's real builds.

Import from a build script in <workspace>/working/<talk>/ (works on Windows and Mac):
    import json, sys; from pathlib import Path
    sys.path.insert(0, str(Path(json.loads((Path.home() / ".ppt-partner.json").read_text())["kit"]) / "tools"))
    from slide_helpers import *

Colors and fonts below default to Chris You's look (navy and mint, Aptos). For another look call use_look() once at the top
of build.py, e.g. use_look(theme_palette(prs)) for a template, or use_look(dark="1E2A38", font="Calibri",
title_font="Georgia") for a style.md palette; text(), header() and friends then follow it.
"""
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.dml import MSO_LINE_DASH_STYLE

from kit_paths import KIT, cache_dir

ICONS = KIT / "icons"
LUCIDE = ICONS / "lucide"  # lucide.dev line icons, ISC license; works everywhere
# Windows-only: the Segoe MDL2 icon font that ships with Windows (codes at learn.microsoft.com,
# "Segoe MDL2 Assets icons"). glyph() fails with a clear message elsewhere; use lucide() instead.
MDL2 = "C:/Windows/Fonts/segmdl2.ttf"

# Palette: Chris You's look by default (setup/patterns.md); use_look() switches it
DARK, DARKER, RING = "152C6F", "0E1F52", "1F5A94"
MINT, PEACH, LIGHT, GRAY = "EEF6F4", "FBE4C8", "EAF1F8", "EEF0F0"
INK, MUTED, FAINT, ORANGE, TEAL, PALE = "1F2D2B", "5B6770", "B8C4C2", "E8871E", "467886", "98C6BC"
TITLE_FONT, BODY_FONT = "Aptos", "Aptos"


def use_look(pal=None, *, dark=None, accent=None, accent_light=None, card=None, font=None, title_font=None):
    """Point the helpers at another look: a palette dict from theme_palette()/deck_look(), or single values."""
    global DARK, TEAL, PALE, MINT, LIGHT, TITLE_FONT, BODY_FONT
    pal = dict(pal or {})
    for k, v in (("dark", dark), ("accent", accent), ("accent_light", accent_light), ("card", card), ("font", font)):
        if v: pal[k] = v
    DARK = pal.get("dark", DARK); TEAL = pal.get("accent", TEAL); PALE = pal.get("accent_light", PALE)
    MINT = LIGHT = pal.get("card", MINT)
    BODY_FONT = pal.get("font", BODY_FONT); TITLE_FONT = title_font or pal.get("font", TITLE_FONT)
    # `from slide_helpers import *` copied the old values into the build script; update those copies too
    caller = sys._getframe(1).f_globals
    for name in ("DARK", "TEAL", "PALE", "MINT", "LIGHT", "TITLE_FONT", "BODY_FONT"):
        if name in caller: caller[name] = globals()[name]


def rgb(h): return RGBColor.from_string(h)


def new_deck():
    """16:9 deck plus its blank layout."""
    prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
    return prs, prs.slide_layouts[6]


def glyph(code, color):
    """Render one Segoe MDL2 icon (hex code like "E7BE") to a cached PNG in one color. Windows only."""
    if not Path(MDL2).exists():
        raise RuntimeError(f"Segoe MDL2 icons need Windows ({MDL2} not found). Use a Lucide name instead, "
                           f"e.g. find_lucide(\"robot\").")
    p = cache_dir() / f"{code}_{color}.png"
    if not p.exists():
        im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(im); f = ImageFont.truetype(MDL2, 200)
        ch = chr(int(code, 16)); l, t, r, b = d.textbbox((0, 0), ch, font=f)
        d.text(((256 - (r - l)) / 2 - l, (256 - (b - t)) / 2 - t), ch, font=f, fill="#" + color)
        im.save(p)
    return str(p)


def lucide(name, color, stroke=2):
    """Render one Lucide line icon (name like "bot", see icons/lucide/svg/) to a cached PNG in one color."""
    import pymupdf
    p = cache_dir() / f"lucide-{name}_{color}_{stroke}.png"
    if not p.exists():
        f = LUCIDE / "svg" / f"{name}.svg"
        if not f.exists():
            import difflib
            names = [x.stem for x in (LUCIDE / "svg").glob("*.svg")]
            near = difflib.get_close_matches(name, names, n=5, cutoff=0.5) or find_lucide(name.split("-")[0])[:5]
            raise FileNotFoundError(f"No Lucide icon {name!r}. Close names: {', '.join(near) or 'none'}. Search with find_lucide(\"word\").")
        svg = f.read_text(encoding="utf-8")
        svg = svg.replace("currentColor", "#" + color).replace('stroke-width="2"', f'stroke-width="{stroke}"')
        doc = pymupdf.open(stream=svg.encode(), filetype="svg")
        doc[0].get_pixmap(matrix=pymupdf.Matrix(256 / 24, 256 / 24), alpha=True).save(str(p))
    return str(p)


def find_lucide(word):
    """Lucide icon names whose name or tags contain word, e.g. find_lucide("database")."""
    import json
    tags = json.loads((LUCIDE / "tags.json").read_text(encoding="utf-8"))
    w = word.lower()
    return sorted(n for n, t in tags.items() if w in n or any(w in x.lower() for x in t))


def box(s, x, y, w, h, fill=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, line=None, dash=False, radius=0.06):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    if fill: sh.fill.solid(); sh.fill.fore_color.rgb = rgb(fill)
    else: sh.fill.background()
    if line:
        sh.line.color.rgb = rgb(line); sh.line.width = Pt(1)
        if dash: sh.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    else: sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def text(s, x, y, w, h, t, size=12, color=None, font=None, bold=False, italic=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, after=0):
    """Text box. Pass a list for several paragraphs. Color and font default to the current look."""
    color, font = color or INK, font or BODY_FONT
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04); tf.margin_top = tf.margin_bottom = Inches(0.02)
    lines = t if isinstance(t, list) else [t]
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if after: p.space_after = Pt(after)
        r = p.add_run(); r.text = ln
        r.font.size = Pt(size); r.font.name = font; r.font.bold = bold; r.font.italic = italic
        r.font.color.rgb = rgb(color)
    return tb


def icon(s, cx, cy, d, code, circle, glyph_color, ratio=0.55):
    """Colored circle with an icon centered in it. code is an uppercase Segoe hex code ("E99A") or a Lucide name ("bot")."""
    box(s, cx - d / 2, cy - d / 2, d, d, fill=circle, shape=MSO_SHAPE.OVAL)
    g = d * ratio
    png = glyph(code, glyph_color) if re.fullmatch(r"[0-9A-F]{4}", code) else lucide(code, glyph_color)
    s.shapes.add_picture(png, Inches(cx - g / 2), Inches(cy - g / 2), Inches(g), Inches(g))


def header(s, title, sub=None, n=None, total=None):
    text(s, 0.6, 0.5, 12.13, 0.65, title, 30, DARK, TITLE_FONT, bold=True)
    if sub: text(s, 0.6, 1.15, 12.13, 0.4, sub, 15, MUTED)
    if n: text(s, 12.23, 7.08, 0.7, 0.3, f"{n} / {total}" if total else str(n), 10, FAINT)


def bg(s, color):
    f = s.background.fill; f.solid(); f.fore_color.rgb = rgb(color)


def notes(s, t): s.notes_slide.notes_text_frame.text = t


# ---------------------------------------------------------------- drawing: show it, don't tell it
# Small pieces for slides that draw a process instead of listing it. Lay out from a grid: compute the
# column x's and row y's once (cols(), rows()) and place everything from them, so edges line up.

def cols(x0, total_w, n, gap):
    """x of n equal columns across total_w, and the column width: xs, w = cols(0.6, 12.13, 4, 0.55)."""
    w = (total_w - gap * (n - 1)) / n
    return [round(x0 + i * (w + gap), 3) for i in range(n)], round(w, 3)


def rows(y0, total_h, n, gap):
    """y of n equal rows down total_h, and the row height."""
    h = (total_h - gap * (n - 1)) / n
    return [round(y0 + i * (h + gap), 3) for i in range(n)], round(h, 3)


def arrow(s, x1, y1, x2, y2, color=None, w=2.25, dash=False, both=False):
    """A straight arrow from (x1, y1) to (x2, y2). Start and end on box edges, not inside boxes."""
    from pptx.oxml.ns import qn
    from lxml import etree
    c = s.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color or TEAL); c.line.width = Pt(w)
    if dash: c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    ln = c.line._get_or_add_ln()
    for end in (["a:headEnd", "a:tailEnd"] if both else ["a:tailEnd"]):
        e = etree.SubElement(ln, qn(end)); e.set("type", "triangle"); e.set("w", "med"); e.set("len", "med")
    return c


def num(s, x, y, n, d=0.42, fill=None, color="FFFFFF"):
    """A numbered square (step 1, 2, 3...), top-left at (x, y)."""
    box(s, x, y, d, d, fill or DARK, radius=0.2)
    text(s, x, y, d, d, str(n), 16, color, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


def dot(s, cx, cy, d, fill, line=None):
    """A circle centered at (cx, cy)."""
    return box(s, cx - d / 2, cy - d / 2, d, d, fill, shape=MSO_SHAPE.OVAL, line=line)


def picture(s, path, cx, cy, d):
    """A square picture (icon PNG, robot, avatar) centered at (cx, cy)."""
    return s.shapes.add_picture(str(path), Inches(cx - d / 2), Inches(cy - d / 2), Inches(d), Inches(d))


def actor(s, cx, cy, d, name, fill="FFFFFF", line=None, icon_color=None, label=None, label_size=13):
    """Someone or something that acts: a Lucide icon (or the agent robot: name="agent") in a circle,
    with an optional label under it. Draw people, agents and systems as actors and connect them with arrow()."""
    dot(s, cx, cy, d, fill, line=line if line is not None else DARK)
    if name == "agent":
        picture(s, ICONS / "agents" / "agent-robot.png", cx, cy, d * 0.78)
    else:
        picture(s, lucide(name, icon_color or DARK), cx, cy, d * 0.55)
    if label:
        text(s, cx - 1.2, cy + d / 2 + 0.05, 2.4, 0.4, label, label_size, INK, bold=True, align=PP_ALIGN.CENTER)


def placeholder_lines(s, x, y, w, n, gap=0.2, h=0.1, color="C9D3D8"):
    """Gray bars that stand for text in a mock document or screen (no fake words needed)."""
    for i in range(n):
        box(s, x, y + i * gap, w * (0.95 if i % 2 == 0 else 0.7), h, color, radius=0.5)


def meter(s, x, y, w, frac, h=0.16, fill=None, track="DCE4E8"):
    """A small progress or score bar: frac from 0 to 1."""
    box(s, x, y, w, h, track, radius=0.5)
    if frac > 0: box(s, x, y, max(h, w * frac), h, fill or TEAL, radius=0.5)


def window(s, x, y, w, h, title=None):
    """A mock app window: white card with a gray title bar and three dots. Draw its contents inside."""
    box(s, x, y, w, h, "FFFFFF", line="C9D3D8", radius=0.04)
    box(s, x, y, w, 0.3, "EEF0F0", shape=MSO_SHAPE.RECTANGLE)
    for i, c in enumerate(("E06C5A", "E8B04B", "6BB36B")):
        dot(s, x + 0.18 + i * 0.16, y + 0.15, 0.09, c)
    if title: text(s, x + 0.7, y, w - 0.8, 0.3, title, 11, MUTED, anchor=MSO_ANCHOR.MIDDLE)
