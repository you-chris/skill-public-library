"""One-time style check: build the same three sample slides in a preset, on a base look, so the user can
see it before their first real deck.

    python setup/style_check.py <preset> [--base chris|<template .potx/.pptx>] [--out DIR]
        preset: minimal-text, balanced (the sample style), text-heavy

Balanced is the sample slides (setup/patterns.md) with the sample text swapped in. Minimal text
(presentation-first) and Text-heavy (reading-first) have their own layouts. The base sets colors, fonts,
the title slide and the footer; on the user's own template the sample slides are restyled to its theme. Writes
<out>/style-check-<preset>-<base>.pptx (out defaults to the workspace's archive/style-check/<preset>-<base>/, so runs never share a renders folder); render it
with `python tools/render.py <deck> --sheet` and show the user renders/sheet.png.
The content is real (it describes this kit), so the comparison is about style, not wording.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import slide_helpers as h
import layouts as L
from kit_paths import KIT, workspace
from slide_copy import (copy_slide, drop_footer, find, fit_title, keep_only, open_deck, restyle,
                        swap_picture, swap_text, theme_palette)

EX = KIT / "examples"
KICKOFF = EX / "meetings" / "2026-09-23 CANOPY Kickoff Deck.pptx"
TALK = EX / "talks" / "2026-10-08 Research Workflow Talk.pptx"
BASES = {"chris": KICKOFF}  # "chris" = the kit's own look, no logos; any other base is a path to the user's own template


def base_file(base):
    return BASES.get(base) or Path(base).expanduser()


def base_name(base):
    return base if base in BASES else Path(base).stem
NOTES = {
    "title": "The kit builds decks with you in rounds: pitch, build, look, hand over.",
    "stats": "Everything here is shared. Icons recolor to your palette, templates set the brand, and the "
             "example decks are there to borrow shapes and layouts from.",
    "steps": "You approve the pitch before anything is built, every slide gets looked at before you see it, "
             "and your own edits between rounds are kept.",
}
STEP_ICONS = [("Picture 12", "file-pen-line"), ("Picture 21", "wrench"), ("Picture 30", "eye"), ("Picture 39", "file-check")]


def fill_title_placeholders(s, title, subtitle, name, date):
    """Fill a template's title slide by what each box is for. Templates label their boxes ("DATE HERE",
    "Name Here", "Unit Here"); use those labels, leave boxes nobody needs empty (empty ones don't show),
    and fall back to position (first box under the title = subtitle, the next = name and date)."""
    prompts = {ph.placeholder_format.idx: ph.text_frame.text.lower() for ph in s.slide_layout.placeholders if ph.has_text_frame}
    title_ph = next((ph for ph in s.placeholders if ph.placeholder_format.idx == 0), None)
    if title_ph is not None: title_ph.text = title
    title_top = title_ph.top if title_ph is not None else 0
    used, rest = set(), []
    for ph in s.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 0 or not ph.has_text_frame: continue
        pr = prompts.get(idx, "")
        if "subtitle" in pr and "subtitle" not in used: ph.text = subtitle; used.add("subtitle")
        elif "date" in pr and "date" not in used: ph.text = date; used.add("date")
        elif "name" in pr and "name" not in used: ph.text = name; used.add("name")
        elif idx == 1 and "subtitle" not in used: ph.text = subtitle; used.add("subtitle")
        else: rest.append(ph)
    below = sorted((ph for ph in rest if ph.top > title_top), key=lambda ph: ph.top)
    if "subtitle" not in used and below: below.pop(0).text = subtitle; used.add("subtitle")
    if "name" not in used and below:
        below.pop(0).text = f"{name}  ·  {date}" if "date" not in used else name


def title_slide(base):
    """Balanced starts from the base's own title slide, filled with the sample title."""
    if base == "chris":
        prs = open_deck(KICKOFF); keep_only(prs, [1])
        swap_text(prs.slides[0], {"CANOPY Kickoff": "ppt-partner", "Harbor Grand Challenges 2026 full proposal": "Your name  |  October 2026",
                                  "Cooling Ashford's Neighborhoods": "Slides that take fewer rounds"})
        pal = None
    else:
        prs = open_deck(base_file(base)); keep_only(prs, [])
        layouts = list(prs.slide_layouts)
        s = prs.slides.add_slide(next((l for l in layouts if "title" in l.name.lower() and "only" not in l.name.lower()), layouts[0]))
        fill_title_placeholders(s, "ppt-partner", "Slides that take fewer rounds", "Your name", "October 2026")
        pal = theme_palette(prs)
    h.notes(prs.slides[0], NOTES["title"])
    return prs, pal


def stats(prs, ink):
    """The Kickoff deck's stat tiles with the sample content."""
    s = copy_slide(prs, KICKOFF, 3)
    swap_text(s, {"The opportunity: Harbor Grand Challenges": "Everything a deck needs is already in the kit",
                  "$25M": "2,121", "$6M+": "2", "~80": "7",
                  "The Harbor Foundation's Grand": "Shared, so nobody rebuilds them for every talk",
                  "a year, for two years": "line icons, recolored to any palette",
                  "per Grand Challenges": "your own template, with its fonts and colors",
                  "letters of intent": "finished example decks to borrow from",
                  "WHAT HARBOR IS LOOKING FOR": "AND FOR EACH PERSON",
                  "Big, bold ideas": "Your own style file", "An ambitious vision": "It records your corrections, so each deck needs fewer",
                  "A real path to impact": "Your edits kept", "Pilots, city adoption": "Hand edits between rounds carry into every rebuild",
                  "harborfoundation.org/grand-challenges": ""})
    swap_picture(find(s, name="Graphic 8"), h.lucide("file-pen-line", ink))
    swap_picture(find(s, name="Graphic 10"), h.lucide("shield-check", ink))
    return s


def steps(prs, ink):
    """The Research Workflow talk's step tiles with the sample content."""
    s = copy_slide(prs, TALK, 3)
    swap_text(s, {"Where we're going today": "Four steps from outline to finished deck",
                  "Context and skills": "Pitch", "Live setup": "Build", "Research workflows": "Render", "Sharing in the lab": "Hand over",
                  "The context you give AI": ("You approve the pitch first.  ", "Your own edits are kept every round."),
                  "3 min": "you", "4 min": "kit",
                  "Why context matters": "A plan of every slide, agreed first", "Real notes": "The deck in code, from real shapes",
                  "Skills people here use": "Every slide looked at as an image", "Two fun builds": "The deck, plus a note on how it got here"})
    for name, ic in STEP_ICONS:
        swap_picture(find(s, name=name), h.lucide(ic, ink, stroke=1.5))
    return s


# ---------------------------------------------------------------- the two ends: their own layouts (tools/layouts.py)
STEPS = [("Pitch", "file-pen-line", "Every slide is planned first, and you approve the layout before anything is built."),
         ("Build", "wrench", "The deck is written in code from real example slides, so cards, tiles and spacing match."),
         ("Render", "eye", "Every slide is rendered and checked as an image, then fixed until nothing overflows."),
         ("Hand over", "file-check", "You get the deck and a short note on how it got there; later edits are kept.")]


def minimal_deck(base):
    """Presentation-first: read from the back of the room, one idea per slide, the speaker carries the rest."""
    prs = open_deck(base_file(base)); keep_only(prs, [])
    pal, lay, chris_look = L.deck_look(prs, base)
    s = L.dark_slide(prs, lay, pal, chris_look)
    L.big_title(s, pal, "ppt-partner", "Your name  ·  October 2026")
    h.notes(s, NOTES["title"])
    s = L.dark_slide(prs, lay, pal, chris_look)
    L.stat_row(s, pal, "What's already in the kit",
               [("2,121", "icons", "shapes"), ("1", "template", "layout-template"), ("9", "examples", "presentation")], chris_look)
    h.notes(s, NOTES["stats"])
    s = L.light_slide(prs, lay)
    L.icon_line(s, pal, "Four steps", [(name, ic) for name, ic, _ in STEPS], chris_look)
    L.footer(s, chris_look); h.notes(s, NOTES["steps"])
    return prs


def text_heavy_deck(base):
    """Reading-first: structured like a report page, so it makes sense with no one presenting."""
    prs, _ = title_slide(base)  # a cover is a cover: the same title slide as Balanced
    pal, lay, chris_look = L.deck_look(prs, base)
    s = L.light_slide(prs, lay)
    L.report_head(s, pal, "Everything a deck needs is already in the kit", "Shared, so nobody rebuilds these for every talk", chris_look)
    L.report_table(s, pal, [("What", "Count", "What it's for"),
                            ("Icons", "2,121", "Lucide line icons, recolored to any palette"),
                            ("Template", "1", "Your own, with its fonts, colors and title slide"),
                            ("Example decks", "9", "Talks, meetings and proposal figures to copy slides from"),
                            ("Tools", "6", "Wireframes, slide copier, edit protection and lint, renderer, contact sheet")])
    L.sidebar(s, pal, "STILL YOURS", ["The message each slide carries.", "A style file that learns from your corrections.",
                                      "Your hand edits, kept in every rebuild.", "The final word on every slide."], hgt=4.0)
    L.t(s, pal, 0.6, 5.95, 8, 0.3, "Counts from the kit's own folders, October 2026.", 12, L.GRAY)
    L.footer(s, chris_look); h.notes(s, NOTES["stats"])
    s = L.light_slide(prs, lay)
    L.report_head(s, pal, "Four steps from outline to finished deck", "Each round runs through all four; you approve before anything is built", chris_look)
    L.numbered_rows(s, pal, [(name, line) for name, _, line in STEPS])
    L.sidebar(s, pal, "BETWEEN ROUNDS", "You can edit the .pptx by hand at any point. Before every rebuild the kit checks for your "
                                        "changes, backs up the deck and carries your edits into the new version. Nothing you add "
                                        "is overwritten.", hgt=4.4)
    L.footer(s, chris_look); h.notes(s, NOTES["steps"])
    return prs


def build(preset, base):
    if preset == "minimal-text": return minimal_deck(base)
    if preset == "text-heavy": return text_heavy_deck(base)
    prs, pal = title_slide(base)
    ink = pal["dark"] if pal else "152C6F"
    for make, key in ((stats, "stats"), (steps, "steps")):
        s = make(prs, ink)
        h.notes(s, NOTES[key])
        if pal:  # a template base: example colors and font mapped to the template's, and its own footer
            restyle(s, pal); drop_footer(s); fit_title(s)
    return prs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("preset", choices=["minimal-text", "balanced", "text-heavy"])
    ap.add_argument("--base", default="chris", help="chris, or a path to the user's own template")
    ap.add_argument("--out")
    a = ap.parse_args()
    preset, base = a.preset, a.base
    ws = workspace()
    out = Path(a.out) if a.out else (ws / "archive" / "style-check" / f"{preset}-{base_name(base)}" if ws else Path.cwd())
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"style-check-{a.preset}-{base_name(base)}.pptx"
    build(preset, base).save(path)
    print(path)


if __name__ == "__main__":
    main()
