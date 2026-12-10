"""Layout pieces for the Minimal text (presentation-first) and Text-heavy (reading-first) presets.

Balanced copies real slides from examples/ with slide_copy.py; these two presets draw their own layouts, and
these functions are those layouts. Each takes `pal`, the look's palette, from `deck_look()`.

    from layouts import *
    prs = open_deck(base_file); keep_only(prs, [])            # or keep the base's own title slide
    pal, lay, chris_look = deck_look(prs, "chris")                  # "chris" or a template look
    s = dark_slide(prs, lay, pal, chris_look)                       # Minimal: a full dark slide
    big_title(s, pal, "ppt-partner", "Your name  ·  October 2026")
    s = light_slide(prs, lay)
    report_head(s, pal, "Title", "Gray subtitle", chris_look)       # Text-heavy: title + subtitle
    numbered_rows(s, pal, [("Pitch", "Every slide ..."), ...]); sidebar(s, pal, "LABEL", "Body text")
    footer(s, chris_look)

Positions are in inches on a 13.33 x 7.5 slide, like slide_helpers. Change them freely per slide.
"""
from pathlib import Path

import slide_helpers as h
from kit_paths import KIT, settings
from slide_copy import _mix, fit_title, theme_palette

CHRIS_LOOK = {"dark": "152C6F", "accent": "467886", "accent_light": "98C6BC", "card": "EEF6F4", "font": "Aptos"}
INK, GRAY = "1F2D2B", "5B6770"


def deck_look(prs, look):
    """(palette, {"light": layout, "dark": layout}, is_chris_look) for a deck opened on that look.
    "chris" is Chris You's palette on a blank deck, with no logos; anything else is a template's own theme."""
    lay = {l.name: l for l in prs.slide_layouts}
    if look == "chris":
        return CHRIS_LOOK, {"light": lay["DEFAULT"], "dark": lay["DEFAULT"]}, True
    light = lay.get("One Column") or lay.get("Title Only") or lay.get("Blank") or list(prs.slide_layouts)[-1]
    dark = lay.get("Section Break") or light
    return theme_palette(prs), {"light": light, "dark": dark}, False


def _blank(prs, layout):
    s = prs.slides.add_slide(layout)
    for ph in list(s.placeholders): ph._element.getparent().remove(ph._element)
    return s


def light_slide(prs, lay):
    return _blank(prs, lay["light"])


def dark_slide(prs, lay, pal, chris_look):
    """A full dark slide: the Chris look paints it navy; a template uses its own dark layout."""
    s = _blank(prs, lay["dark"])
    if chris_look: h.bg(s, pal["dark"])
    return s


def t(s, pal, x, y, w, hgt, txt, size, color, bold=False, align=h.PP_ALIGN.LEFT, after=0):
    """Text in the look's font."""
    return h.text(s, x, y, w, hgt, txt, size, color, pal["font"], bold=bold, align=align, after=after)


def footer(s, chris_look):
    """The user's own footer image (settings.json "footer"), if they set one, on the Chris look.
    Templates bring their own footer. Never a footer or logo from the kit's examples."""
    path = (settings() or {}).get("footer")
    if chris_look and path and Path(path).exists():
        s.shapes.add_picture(str(path), h.Inches(0.42), h.Inches(6.9), height=h.Inches(0.35))


# ---------------------------------------------------------------- Minimal text: seen, not read
def big_title(s, pal, title, sub):
    """Huge white title, a short accent rule, one small line under it (on a dark slide)."""
    t(s, pal, 0.9, 2.3, 11.5, 1.6, title, 88, "FFFFFF", bold=True)
    h.box(s, 0.95, 4.05, 1.6, 0.09, fill=pal["accent_light"], shape=h.MSO_SHAPE.RECTANGLE)
    t(s, pal, 0.9, 4.35, 11, 0.5, sub, 20, pal["accent_light"])


def stat_row(s, pal, title, items, chris_look):
    """Up to three big numbers on a dark slide, one word each, divided by thin rules. items: (number, word, lucide icon)."""
    D, L = pal["dark"], pal["accent_light"]
    t(s, pal, 0.9, 0.6, 11.5, 0.7, title, 30, "FFFFFF", bold=True)
    for i, (num, word, ic) in enumerate(items):
        x = 0.9 + i * 4.0
        if i: h.box(s, x - 0.35, 2.0, 0.02, 3.3, fill=_mix(D, 0.25), shape=h.MSO_SHAPE.RECTANGLE)
        s.shapes.add_picture(h.lucide(ic, L, stroke=1.5), h.Inches(x), h.Inches(2.0), h.Inches(0.9), h.Inches(0.9))
        t(s, pal, x - 0.05, 3.15, 3.5, 1.4, num, 80 if chris_look else 70, "FFFFFF", bold=True)  # template fonts run wider
        t(s, pal, x, 4.75, 3.6, 0.6, word, 26, L)


def icon_line(s, pal, title, steps, chris_look):
    """A process as big icon circles on one line, a short name under each. steps: (name, lucide icon)."""
    D = pal["dark"]
    t(s, pal, 0.9, 0.6, 11.5, 0.7, title, 34, D, bold=True)
    if not chris_look: fit_title(s)
    h.box(s, 1.9, 3.55, 9.6, 0.12, fill=pal["card"], shape=h.MSO_SHAPE.RECTANGLE)
    gap = round(9.6 / max(1, len(steps) - 1), 4)
    for i, (name, ic) in enumerate(steps):
        cx = 1.9 + i * gap
        h.icon(s, cx, 3.6, 2.0, ic, D, "FFFFFF", ratio=0.5)
        t(s, pal, cx - 1.5, 4.95, 3.0, 0.6, name, 28, D, bold=True, align=h.PP_ALIGN.CENTER)


# ---------------------------------------------------------------- Text-heavy: read without a presenter
def report_head(s, pal, title, sub, chris_look):
    """28 pt title and a gray subtitle that states the takeaway."""
    t(s, pal, 0.6, 0.4, 12.1, 0.6, title, 28, pal["dark"], bold=True)
    t(s, pal, 0.6, 1.0, 12.1, 0.4, sub, 15, GRAY)
    if not chris_look: fit_title(s)


def sidebar(s, pal, label, body, y=1.75, hgt=4.6):
    """A tinted callout box on the right with a small all-caps label; body is a string or a list of paragraphs."""
    h.box(s, 9.0, y, 3.73, hgt, fill=pal["card"])
    h.box(s, 9.0, y, 0.07, hgt, fill=pal["accent"], shape=h.MSO_SHAPE.RECTANGLE)
    t(s, pal, 9.3, y + 0.25, 3.3, 0.3, label, 12, pal["accent"], bold=True)
    t(s, pal, 9.3, y + 0.65, 3.25, hgt - 0.8, body, 14, INK, after=10)


def report_table(s, pal, rows, widths=(1.9, 1.0, 5.2), x=0.6, y=1.75, w=8.1, hgt=4.0):
    """A table with a dark header row and banded rows; the first columns bold. rows[0] is the header."""
    D, C = pal["dark"], pal["card"]
    tbl = s.shapes.add_table(len(rows), len(rows[0]), h.Inches(x), h.Inches(y), h.Inches(w), h.Inches(hgt)).table
    for c, cw in enumerate(widths): tbl.columns[c].width = h.Inches(cw)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = tbl.cell(r, c); cell.fill.solid(); cell.fill.fore_color.rgb = h.rgb(D if r == 0 else ("FFFFFF" if r % 2 else C))
            cell.margin_left = cell.margin_right = h.Inches(0.12)
            tf = cell.text_frame; tf.text = val; tf.word_wrap = True
            for run in tf.paragraphs[0].runs:
                run.font.size = h.Pt(14); run.font.name = pal["font"]; run.font.bold = (r == 0 or c < len(row) - 1)
                run.font.color.rgb = h.rgb("FFFFFF" if r == 0 else (D if c < len(row) - 1 else INK))
    return tbl


def numbered_rows(s, pal, rows, y=1.75, step=1.12):
    """Numbered rows divided by thin rules: number, bold name, then full sentences. rows: (name, sentences)."""
    for i, (name, line) in enumerate(rows):
        yy = y + i * step
        if i: h.box(s, 0.6, yy - 0.08, 8.1, 0.015, fill="D5DBE0", shape=h.MSO_SHAPE.RECTANGLE)
        t(s, pal, 0.6, yy, 0.6, 0.6, str(i + 1), 28, pal["accent"], bold=True)
        t(s, pal, 1.3, yy + 0.02, 2.0, 0.4, name, 18, pal["dark"], bold=True)
        t(s, pal, 3.3, yy + 0.04, 5.4, 1.0, line, 14, INK)
