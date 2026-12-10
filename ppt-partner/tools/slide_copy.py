"""Copy real slides from an example or past deck into the deck you're building, then swap their words and pictures.

This is how "copy the real shape, don't approximate it" works in practice: the cards, tiles, icons and
spacing come across exactly, and only the content changes.

    from slide_copy import copy_slide, duplicate_slide, swap_text, swap_picture, find, keep_only, restyle, theme_palette, open_deck

    prs = Presentation(KIT / "examples/meetings/2026-09-23 CANOPY Kickoff Deck.pptx")
    keep_only(prs, [1, 4])                     # start from a copy of a deck, keep slides 1 and 4
    s = copy_slide(prs, KIT / "examples/talks/2026-10-08 Research Workflow Talk.pptx", 3)  # add one from another deck
    swap_text(s, {"Where we're going today": "Four steps from outline to finished deck"})
    swap_picture(find(s, name="Picture 12"), lucide("file-pen-line", "152C6F"))

Use the same deck (or decks built on the same theme) as the base, so theme fonts and colors carry over.
To use an example slide in another template, copy it into that template's deck and run
`restyle(slide, theme_palette(prs))`: the example's colors map to the template's by role and its font to the template's.
For a palette from the user's style.md, pass extra `colors={"152C6F": "1E2A38", ...}` and `title_font=`.

copy_slide puts the copy on a blank layout, which is right for content slides. A title or section slide that
draws its look from its layout (most templates and imported decks) should instead be kept in place: open
that deck and keep_only() the slides you want (in the order given), reuse one with duplicate_slide(), and
add slides from other decks with copy_slide.

Text matching ignores non-breaking spaces, so "Grants Admin" finds "Grants\xa0Admin".
Run `python tools/deck_guard.py inventory <deck>` first to see each slide's shape names and text.
Charts and embedded objects copy as their parts; check them in the render.
"""
import copy
import io
from pathlib import Path

from pptx import Presentation
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.util import Emu

R_ATTRS = (qn("r:embed"), qn("r:link"), qn("r:id"), qn("r:pict"))


def keep_only(prs, numbers):
    """Delete every slide except the given 1-based numbers, and put the kept ones in the order given."""
    ids = prs.slides._sldIdLst
    entries = list(ids)
    keep = [entries[n - 1] for n in numbers]
    for sld in entries:
        if sld not in keep:
            prs.part.drop_rel(sld.get(qn("r:id")))
            ids.remove(sld)
    for sld in keep:  # reorder to the requested order
        ids.remove(sld); ids.append(sld)
    return prs


def duplicate_slide(prs, number):
    """Append a copy of slide `number` (1-based) of this same deck, on its own layout, so a look that lives in
    the layout (a user's own deck, a template) comes along. Returns the new slide."""
    src = prs.slides[number - 1]
    new = prs.slides.add_slide(src.slide_layout)
    for ph in list(new.placeholders):
        ph._element.getparent().remove(ph._element)
    bg = src._element.cSld.find(qn("p:bg"))
    if bg is not None:
        new._element.cSld.insert(0, copy.deepcopy(bg))
    tree = new.shapes._spTree
    for el in list(src.shapes._spTree)[2:]:
        tree.append(copy.deepcopy(el))
    for node in new._element.iter():
        for attr in R_ATTRS:
            rid = node.get(attr)
            if rid and rid in src.part.rels:
                rel = src.part.rels[rid]
                node.set(attr, new.part.relate_to(rel.target_ref if rel.is_external else rel.target_part, rel.reltype,
                                                  is_external=rel.is_external) if rel.is_external else new.part.relate_to(rel.target_part, rel.reltype))
    if src.has_notes_slide and src.notes_slide.notes_text_frame.text.strip():
        new.notes_slide.notes_text_frame.text = src.notes_slide.notes_text_frame.text
    return new


def _blank_layout(prs):
    for name in ("Blank", "DEFAULT", "One Column", "Title Only"):
        for lay in prs.slide_layouts:
            if lay.name == name: return lay
    return prs.slide_layouts[len(prs.slide_layouts) - 1]


def _copy_rel(src_part, dst_part, rid):
    rel = src_part.rels[rid]
    if rel.is_external:
        return dst_part.relate_to(rel.target_ref, rel.reltype, is_external=True)
    target = rel.target_part
    ext = str(target.partname).rsplit(".", 1)[-1]
    tmpl = str(target.partname).rsplit("/", 1)[0] + "/" + "".join(c for c in target.partname.filename.rsplit(".", 1)[0] if not c.isdigit()) + "%d." + ext
    new = Part(dst_part.package.next_partname(tmpl), target.content_type, dst_part.package, target.blob)
    return dst_part.relate_to(new, rel.reltype)


def copy_slide(dst, src, number):
    """Append slide `number` (1-based) of `src` (a path or Presentation) to `dst`; returns the new slide."""
    src_prs = src if isinstance(src, Presentation().__class__) else Presentation(str(src))
    s = src_prs.slides[number - 1]
    new = dst.slides.add_slide(_blank_layout(dst))
    for ph in list(new.placeholders):
        ph._element.getparent().remove(ph._element)
    bg = s._element.cSld.find(qn("p:bg"))
    if bg is not None:
        new._element.cSld.insert(0, copy.deepcopy(bg))
    tree = new.shapes._spTree
    for el in list(s.shapes._spTree)[2:]:  # skip the group's own nvGrpSpPr and grpSpPr
        tree.append(copy.deepcopy(el))
    for node in tree.iter():
        for attr in R_ATTRS:
            rid = node.get(attr)
            if rid and rid in s.part.rels:
                node.set(attr, _copy_rel(s.part, new.part, rid))
    for node in (new._element.cSld.find(qn("p:bg")).iter() if bg is not None else []):
        rid = node.get(qn("r:embed"))
        if rid and rid in s.part.rels:
            node.set(qn("r:embed"), _copy_rel(s.part, new.part, rid))
    if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
        new.notes_slide.notes_text_frame.text = s.notes_slide.notes_text_frame.text
    strip_links(new)
    return new


def strip_links(slide):
    """Remove every hyperlink (click and hover) from a slide, and the link targets behind them, so a copied
    slide never carries the source deck's URLs invisibly. Returns how many were removed."""
    n = 0
    for tag in ("a:hlinkClick", "a:hlinkHover"):
        for el in list(slide._element.iter(qn(tag))):
            rid = el.get(qn("r:id"))
            el.getparent().remove(el); n += 1
            if rid and rid in slide.part.rels and slide.part.rels[rid].is_external:
                slide.part.drop_rel(rid)
    return n


def _norm(s):
    return s.replace("\xa0", " ")


def walk(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type == 6:
            yield from walk(sh.shapes)


def find(slide, name=None, text=None, exact=False):
    """First shape with this name, or whose text starts with (or with exact=True, equals) `text`."""
    for sh in walk(slide.shapes):
        if name and sh.name == name: return sh
        if text and sh.has_text_frame:
            t, want = _norm(sh.text_frame.text.strip()), _norm(text)
            if t == want or (not exact and t.startswith(want)): return sh
    raise KeyError(name or text)


def set_text(shape, value):
    """Replace a shape's text, keeping the first run's formatting. A list gives one paragraph per item;
    a tuple fills the existing runs in order, keeping each run's formatting (e.g. a bold lead-in plus a colored rest)."""
    tf = shape.text_frame
    if isinstance(value, tuple):  # one string per existing run, keeping each run's own formatting
        runs = [r for p in tf.paragraphs for r in p.runs]
        if len(value) != len(runs):
            print(f"note: {shape.name!r} has {len(runs)} runs {[r.text for r in runs]}; got {len(value)} values")
        for r, t in zip(runs, value): r.text = t
        for r in runs[len(value):]: r.text = ""
        return
    lines = value if isinstance(value, list) else [value]
    paras = list(tf.paragraphs)
    first = paras[0]
    for p in paras[1:]:
        p._p.getparent().remove(p._p)
    runs = first.runs
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    (runs[0] if runs else first.add_run()).text = lines[0]
    for line in lines[1:]:
        p = copy.deepcopy(first._p)
        tf._txBody.append(p)
        tf.paragraphs[-1].runs[0].text = line


def swap_text(slide, mapping):
    """{old text (or its start): new text or [lines]} for every text shape on the slide, groups included."""
    done = set()
    for sh in walk(slide.shapes):
        if not sh.has_text_frame: continue
        cur = _norm(sh.text_frame.text.strip())
        for old, new in mapping.items():
            o = _norm(old)
            if cur == o or (old not in done and cur.startswith(o)):
                set_text(sh, new); done.add(old); break
    missing = set(mapping) - done
    if missing: raise KeyError(f"no shape with text: {sorted(missing)}")


def _rids(el):
    return {v for e in el.iter() for k, v in e.attrib.items() if k in (qn("r:embed"), qn("r:link"))}


def _prune(part, rids):
    """Drop image links nothing on the slide uses any more, so the old image leaves the file."""
    xml = part._element.xml
    for rid in rids:
        if f'"{rid}"' not in xml and rid in part.rels: part.drop_rel(rid)


def swap_picture(shape, image, fit=True):
    """Point a picture shape at a new image file, centered in the old box at the new image's aspect ratio.
    A group or vector "Graphic" (common for icons in the example decks) is replaced by a picture in its box."""
    from PIL import Image
    if getattr(shape._element, "blipFill", None) is None:
        slide, (x, y, w, hh) = shape.part.slide, (shape.left, shape.top, shape.width, shape.height)
        old = _rids(shape._element)
        shape._element.getparent().remove(shape._element)
        _prune(slide.part, old)
        iw, ih = Image.open(image).size
        sc = min(w / iw, hh / ih)
        return slide.shapes.add_picture(str(image), Emu(int(x + (w - iw * sc) / 2)), Emu(int(y + (hh - ih * sc) / 2)),
                                        Emu(int(iw * sc)), Emu(int(ih * sc)))
    _, rid = shape.part.get_or_add_image_part(str(image))
    old = _rids(shape._element.blipFill)
    blip = shape._element.blipFill.find(qn("a:blip"))
    blip.set(qn("r:embed"), rid)
    ext = blip.find(qn("a:extLst"))  # drop an SVG twin, or PowerPoint keeps showing the old graphic
    if ext is not None: blip.remove(ext)
    src = shape._element.blipFill.find(qn("a:srcRect"))
    if src is not None: shape._element.blipFill.remove(src)
    _prune(shape.part, old - {rid})
    if fit:
        w, h = Image.open(image).size
        bw, bh = shape.width, shape.height
        scale = min(bw / w, bh / h)
        nw, nh = int(w * scale), int(h * scale)
        shape.left, shape.top = Emu(shape.left + (bw - nw) // 2), Emu(shape.top + (bh - nh) // 2)
        shape.width, shape.height = Emu(nw), Emu(nh)


# ---------------------------------------------------------------- restyle copied slides to another template
EXAMPLE_COLORS = {  # what each color in the example decks is for
    "152C6F": "dark",          # titles, tiles, numbered squares
    "1F5A94": "accent",        # question bubbles, links
    "467886": "accent",        # small all-caps labels
    "0F6E56": "accent",        # check marks, positive notes
    "98C6BC": "accent_light",  # accent numbers on navy
    "9FD8CF": "accent_light",  # title-slide band
    "EEF6F4": "card",          # mint cards and bands
    "EAF1F8": "card",          # pale blue tiles
    "DCE9E6": "on_dark",       # small text on navy tiles
}


def _mix(hexc, white):
    """Blend a hex color toward white by `white` (0..1)."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(v + (255 - v) * white):02X}" for v in (r, g, b))


def theme_palette(prs):
    """Roles -> hex colors (and the title font) read from a deck or template's own theme."""
    import re
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    master = prs.slide_masters[0]
    theme = master.part.part_related_by(RT.THEME).blob.decode("utf-8", "ignore")
    col = dict(re.findall(r"<a:(dk2|accent1|accent2)>.*?(?:val|lastClr)=\"([0-9A-Fa-f]{6})\"", theme))
    title = master._element.find(qn("p:txStyles")).find(qn("p:titleStyle"))
    latin = title.find(".//" + qn("a:latin")) if title is not None else None
    font = latin.get("typeface") if latin is not None and not latin.get("typeface", "+").startswith("+") else \
        re.search(r"<a:majorFont><a:latin typeface=\"([^\"]+)\"", theme).group(1)
    dark, a2, a1 = col.get("dk2", "002C71").upper(), col.get("accent2", "0071CE").upper(), col.get("accent1", "4E97E0").upper()
    return {"dark": dark, "accent": a2, "accent_light": a1, "card": _mix(a1, 0.88),
            "on_dark": _mix(a1, 0.7), "font": font}


def restyle(slide, palette, source=EXAMPLE_COLORS, font=None, colors=None, title_font=None):
    """Recolor a copied slide from the example palette to `palette` (from theme_palette), and swap its font.
    colors: extra exact hex -> hex swaps (a style.md palette). title_font: a different font for the title
    (the top-most text box). Picture icons keep their own color: redraw them with lucide() in the new color
    and swap_picture()."""
    font = font or palette.get("font")
    extra = {k.upper(): v for k, v in (colors or {}).items()}
    for el in slide._element.iter():
        val = el.get("val", "").upper() if el.tag == qn("a:srgbClr") else ""
        if val in extra:
            el.set("val", extra[val])
        elif val in source:
            el.set("val", palette[source[val]])
        elif font and el.tag in (qn("a:latin"), qn("a:ea"), qn("a:cs")) and not el.get("typeface", "+").startswith("+"):
            el.set("typeface", font)
    if title_font:
        boxes = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.top is not None]
        if boxes:
            for r in (r for p in min(boxes, key=lambda b: b.top).text_frame.paragraphs for r in p.runs):
                r.font.name = title_font


def drop(slide, *keys):
    """Remove shapes (groups included) by name or by the start of their text."""
    for sh in list(walk(slide.shapes)):
        hit = sh.name in keys or (sh.has_text_frame and any(k and sh.text_frame.text.strip().startswith(k) for k in keys))
        if hit and sh._element.getparent() is not None:
            sh._element.getparent().remove(sh._element)


def drop_footer(slide, below=6.7):
    """Remove pictures sitting in the footer strip (an example deck's footer when the template has its own)."""
    for sh in list(slide.shapes):
        if sh.shape_type == 13 and Emu(sh.top).inches >= below:
            sh._element.getparent().remove(sh._element)


def shift(slide, dy, below=1.0, above=6.7):
    """Move top-level shapes whose top is between `below` and `above` inches (the body, not title or footer) by dy inches."""
    for sh in slide.shapes:
        if sh.top is not None and below <= Emu(sh.top).inches < above:
            sh.top = Emu(int(sh.top + dy * 914400))


def open_deck(path):
    """Open a .pptx, or a .potx template, as a Presentation."""
    import zipfile
    path = Path(path)
    if path.suffix.lower() != ".potx":
        return Presentation(str(path))
    zi, buf = zipfile.ZipFile(path), io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zi.infolist():
            d = zi.read(i.filename)
            if i.filename == "[Content_Types].xml":
                d = d.replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
            zo.writestr(i, d)
    return Presentation(buf)


def fit_title(slide):
    """Snap a copied slide's title (its top-most text box) onto the slide layout's own title position,
    bottom-anchored, so it sits where the template expects (above any rule line the template draws)."""
    from pptx.enum.text import MSO_ANCHOR
    ph = next((p for p in slide.slide_layout.placeholders if p.placeholder_format.idx == 0), None)
    boxes = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.top is not None]
    if ph is None or not boxes: return
    t = min(boxes, key=lambda sh: sh.top)
    t.left, t.top, t.width, t.height = ph.left, ph.top, ph.width, ph.height
    t.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
