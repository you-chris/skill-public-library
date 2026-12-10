"""Motion helpers: Morph transitions and the shapes the animation playbook uses.

Every technique in `playbook.md` (beside this file) runs on one engine: draw the same
named shapes on two slides in different states, then put Morph on the second.
Morph pairs shapes by name; a name starting with "!!" forces the pairing.

    import json, sys; from pathlib import Path
    kit = Path(json.loads((Path.home() / ".ppt-partner.json").read_text())["kit"])
    sys.path[:0] = [str(kit / "tools"), str(kit / "extras" / "animation")]
    from slide_helpers import *
    from motion import *

All positions are in inches, like slide_helpers.
"""
import copy
from lxml import etree
from pptx.util import Inches, Pt, Emu
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

from slide_helpers import rgb

SW, SH = 13.333, 7.5  # 16:9 slide in inches

P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
P159 = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def add_morph(slide, dur=1.5, mode="byObject"):
    """Morph transition INTO this slide. mode: byObject, byWord or byChar.
    Older PowerPoint falls back to a fade."""
    ms = int(dur * 1000)
    xml = (f'<mc:AlternateContent xmlns:mc="{MC}"><mc:Choice xmlns:p159="{P159}" Requires="p159">'
           f'<p:transition xmlns:p="{PNS}" xmlns:p14="{P14}" spd="slow" p14:dur="{ms}">'
           f'<p159:morph option="{mode}"/></p:transition></mc:Choice>'
           f'<mc:Fallback><p:transition xmlns:p="{PNS}" spd="slow"><p:fade/></p:transition></mc:Fallback>'
           f'</mc:AlternateContent>')
    sld = slide._element
    for old in sld.findall(qn("p:transition")) + sld.findall(f"{{{MC}}}AlternateContent"):
        sld.remove(old)
    # transition goes right after clrMapOvr (or cSld), before timing/extLst
    anchor = sld.find(qn("p:clrMapOvr"))
    if anchor is None:
        anchor = sld.find(qn("p:cSld"))
    anchor.addnext(etree.fromstring(xml))


def named(shape, name):
    """Give a shape a Morph-pairing name ("!!" prefix added)."""
    shape.name = name if name.startswith("!!") else "!!" + name
    return shape


def alpha(shape, opacity):
    """Set a solid-filled shape's fill opacity, 0..1."""
    clr = shape.fill._xPr.find(qn("a:solidFill"))[0]
    for a in clr.findall(qn("a:alpha")):
        clr.remove(a)
    etree.SubElement(clr, qn("a:alpha")).set("val", str(int(opacity * 100000)))
    return shape


def solid(shape, color, line=None, line_w=1.0):
    shape.fill.solid(); shape.fill.fore_color.rgb = rgb(color)
    if line:
        shape.line.color.rgb = rgb(line); shape.line.width = Pt(line_w)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def freeform(slide, pts, color, name=None):
    """Closed polygon from [(x, y), ...] in inches."""
    fb = slide.shapes.build_freeform(Inches(pts[0][0]), Inches(pts[0][1]), scale=1.0)
    fb.add_line_segments([(Inches(x), Inches(y)) for x, y in pts[1:]], close=True)
    sh = solid(fb.convert_to_shape(), color)
    return named(sh, name) if name else sh


def seam(n=40, x0=7.4, amp=0.55, tilt=-0.9, seed=3):
    """A brush-stroke seam line from top to bottom: list of (x, y). Deterministic per seed."""
    import math, random
    rnd = random.Random(seed)
    pts = []
    for i in range(n + 1):
        y = -0.1 + (SH + 0.2) * i / n
        x = (x0 + tilt * (y / SH - 0.5) + amp * math.sin(y * 1.3 + seed)
             + 0.25 * math.sin(y * 4.1) + rnd.uniform(-0.06, 0.06))
        pts.append((x, y))
    return pts


def split_pieces(slide, line, color, gap_shift=0.0, left_name="split-L", right_name="split-R", overlap=0.04):
    """Two pieces cut along `line` (from seam()). gap_shift moves the right piece right (open state);
    0 = closed. The right piece is widened by `overlap` so the closed state shows no hairline."""
    left = [(-0.05, -0.1)] + line + [(-0.05, SH + 0.1)]
    right = [(x - overlap + gap_shift, y) for x, y in line] + [(SW + 0.05 + gap_shift, SH + 0.1), (SW + 0.05 + gap_shift, -0.1)]
    return freeform(slide, left, color, left_name), freeform(slide, right, color, right_name)


def spotlight(slide, cx, cy, hx, hy, color, opacity=0.82, name="spot"):
    """Donut whose elliptical hole (semi-axes hx, hy, inches) is centred on (cx, cy).
    The ring is thick enough to cover the whole slide from any hole position.
    Morph between two spotlight() calls with the same name to move or resize the hole.
    Open state: spotlight_open()."""
    D = 2.2 * SW
    w, h = 2 * (hx + D), 2 * (hy + D)
    sh = slide.shapes.add_shape(MSO_SHAPE.DONUT, Inches(cx - w / 2), Inches(cy - h / 2), Inches(w), Inches(h))
    sh.adjustments[0] = D / min(w, h)  # python-pptx scales adj to 0..1 of 100000
    solid(sh, color)
    alpha(sh, opacity)
    return named(sh, name)


def spotlight_open(slide, cx, cy, color, opacity=0.82, name="spot"):
    """Same ring with the hole opened past every slide corner: nothing dimmed."""
    X, Y = max(cx, SW - cx), max(cy, SH - cy)
    return spotlight(slide, cx, cy, X * 1.5, Y * 1.5, color, opacity, name)


def shaped_picture(slide, img, x, y, w, h, prst="round2SameRect", crop=None, adj=None, name=None):
    """Picture drawn inside a preset shape (prst: round2SameRect, snip2SameRect, ellipse, ...).
    crop = (left, top, right, bottom) fractions of the source image to keep out."""
    pic = slide.shapes.add_picture(str(img), Inches(x), Inches(y), Inches(w), Inches(h))
    if crop:
        pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = crop
    geom = pic._element.spPr.find(qn("a:prstGeom"))
    geom.set("prst", prst)
    if adj:
        av = geom.find(qn("a:avLst"))
        for i, v in enumerate(adj, 1):
            etree.SubElement(av, qn("a:gd"), name=f"adj{i}" if len(adj) > 1 else "adj", fmla=f"val {int(v)}")
    return named(pic, name) if name else pic


def outline(shape, color, width=1.0):
    shape.line.color.rgb = rgb(color); shape.line.width = Pt(width)
    return shape


def soft_shadow(shape, blur=8, dist=3, opacity=0.35):
    """Outer drop shadow, straight down."""
    spPr = shape._element.spPr
    for e in spPr.findall(qn("a:effectLst")):
        spPr.remove(e)
    eff = etree.SubElement(spPr, qn("a:effectLst"))
    sd = etree.SubElement(eff, qn("a:outerShdw"), blurRad=str(int(Pt(blur))), dist=str(int(Pt(dist))),
                          dir="5400000", algn="t", rotWithShape="0")
    c = etree.SubElement(sd, qn("a:srgbClr"), val="000000")
    etree.SubElement(c, qn("a:alpha"), val=str(int(opacity * 100000)))
    return shape


def picture_text(slide, tb, img, outline_color=None, outline_w=1.0):
    """Fill every run in text box `tb` with an image (the photo shows only inside the letters)."""
    _, rid = slide.part.get_or_add_image_part(str(img))
    for p in tb.text_frame.paragraphs:
        for r in p.runs:
            rPr = r._r.get_or_add_rPr()
            for tag in ("a:solidFill", "a:noFill", "a:gradFill", "a:blipFill", "a:ln"):
                for e in rPr.findall(qn(tag)):
                    rPr.remove(e)
            fill = etree.fromstring(
                f'<a:blipFill xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{R}" dpi="0" rotWithShape="1">'
                f'<a:blip r:embed="{rid}"/><a:srcRect/><a:stretch><a:fillRect/></a:stretch></a:blipFill>')
            rPr.insert(0, fill)
            if outline_color:
                ln = etree.fromstring(
                    f'<a:ln xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="{int(Pt(outline_w))}">'
                    f'<a:solidFill><a:srgbClr val="{outline_color}"/></a:solidFill></a:ln>')
                rPr.insert(0, ln)  # ln comes before the fill in rPr
    return tb


def warp(tb, prst="textInflateTop"):
    """WordArt-style transform on a text box. textInflateTop / textInflate / textDeflate fill the box;
    the arch family (textArchUp, ...) rides the box's top edge and shrinks, so avoid it for big words.
    Turns auto-fit off, since a resizing box drags the warp around."""
    from pptx.enum.text import MSO_AUTO_SIZE
    tb.text_frame.auto_size = MSO_AUTO_SIZE.NONE
    bodyPr = tb.text_frame._txBody.find(qn("a:bodyPr"))
    for e in bodyPr.findall(qn("a:prstTxWarp")):
        bodyPr.remove(e)
    w = etree.SubElement(bodyPr, qn("a:prstTxWarp"), prst=prst)
    etree.SubElement(w, qn("a:avLst"))
    bodyPr.insert(0, w)  # prstTxWarp must precede autofit elements
    return tb


def link(run, url):
    """Make one text run a hyperlink drawn in the run's own color (not the theme's link blue)."""
    run.hyperlink.address = url
    h = run._r.find(qn("a:rPr")).find(qn("a:hlinkClick"))
    h.append(etree.fromstring(
        '<a:extLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:ext uri="{A12FA001-AC4F-418D-AE19-62706E023703}">'
        '<ahyp:hlinkClr xmlns:ahyp="http://schemas.microsoft.com/office/drawing/2018/hyperlinkcolor" val="tx"/>'
        '</a:ext></a:extLst>'))
    return run


# ---------------------------------------------------------------- in-slide animation (p:timing)
# Effects all start on their own after the slide's transition (no clicks), each with its own delay.
# Build a list with path() / fade_in() / grow(), then call animate(slide, effects) once per slide.

def path(shape, dx, dy, dur=5.0, delay=0.0, repeat=False, smooth=False):
    """Straight motion path by (dx, dy) inches. smooth=False is constant speed (Smooth Start/End = 0)."""
    return dict(kind="path", shape=shape, dx=dx, dy=dy, dur=dur, delay=delay, repeat=repeat, smooth=smooth)


def curve(shape, pts, dur=3.0, delay=0.0, smooth=True):
    """Motion along a polyline [(dx, dy), ...] in inches, relative to where the shape sits."""
    return dict(kind="curve", shape=shape, pts=pts, dur=dur, delay=delay, repeat=False, smooth=smooth)


def fade_in(shape, dur=0.6, delay=0.0):
    return dict(kind="fade", shape=shape, dur=dur, delay=delay, repeat=False, smooth=False)


def wipe_in(shape, direction="left", dur=1.0, delay=0.0):
    """Wipe entrance; direction is where the wipe starts from (left, right, up, down)."""
    return dict(kind="wipe", shape=shape, dir=direction, dur=dur, delay=delay, repeat=False, smooth=False)


def grow(shape, scale=1.15, dur=8.0, delay=0.0):
    """Slow scale emphasis (Ken Burns push-in), constant speed, holds at the end."""
    return dict(kind="grow", shape=shape, scale=scale, dur=dur, delay=delay, repeat=False, smooth=False)


def animate(slide, effects):
    """Write p:timing so every effect plays automatically after the slide appears."""
    ns = f'xmlns:p="{PNS}" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    ids = iter(range(5, 10000))
    pars, builds = [], []
    for e in effects:
        spid = e["shape"].shape_id
        ms, delay = int(e["dur"] * 1000), int(e["delay"] * 1000)
        rep = ' repeatCount="indefinite"' if e["repeat"] else ""
        ease = ' accel="50000" decel="50000"' if e["smooth"] else ' accel="0" decel="0"'
        tgt = f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>'
        if e["kind"] in ("path", "curve"):
            pts = [(e["dx"], e["dy"])] if e["kind"] == "path" else e["pts"]
            d = "M 0 0 " + " ".join(f"L {x / SW:.4f} {y / SH:.4f}" for x, y in pts) + " E"
            body = (f'<p:animMotion origin="layout" path="{d}" pathEditMode="relative" ptsTypes="">'
                    f'<p:cBhvr><p:cTn id="{next(ids)}" dur="{ms}" fill="hold"/>{tgt}'
                    f'<p:attrNameLst><p:attrName>ppt_x</p:attrName><p:attrName>ppt_y</p:attrName></p:attrNameLst>'
                    f'</p:cBhvr></p:animMotion>')
            preset = 'presetID="0" presetClass="path" presetSubtype="0"'
        elif e["kind"] == "grow":
            s = int(e["scale"] * 100000)
            body = (f'<p:animScale><p:cBhvr><p:cTn id="{next(ids)}" dur="{ms}" fill="hold"/>{tgt}</p:cBhvr>'
                    f'<p:by x="{s}" y="{s}"/></p:animScale>')
            preset = 'presetID="6" presetClass="emph" presetSubtype="0"'
        else:  # entrances: make visible, then fade or wipe in
            filt = "fade" if e["kind"] == "fade" else f'wipe({e["dir"]})'
            sub = {"fade": 0, "left": 8, "right": 2, "up": 1, "down": 4}[e.get("dir", "fade") if e["kind"] == "wipe" else "fade"]
            body = (f'<p:set><p:cBhvr><p:cTn id="{next(ids)}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>'
                    f'{tgt}<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>'
                    f'<p:to><p:strVal val="visible"/></p:to></p:set>'
                    f'<p:animEffect transition="in" filter="{filt}"><p:cBhvr><p:cTn id="{next(ids)}" dur="{ms}"/>{tgt}</p:cBhvr></p:animEffect>')
            preset = f'presetID="{10 if e["kind"] == "fade" else 22}" presetClass="entr" presetSubtype="{sub}"'
            builds.append(spid)
        pars.append(f'<p:par><p:cTn id="{next(ids)}" {preset} fill="hold" grpId="0" nodeType="withEffect"{ease}{rep}>'
                    f'<p:stCondLst><p:cond delay="{delay}"/></p:stCondLst><p:childTnLst>{body}</p:childTnLst></p:cTn></p:par>')
    bld = "".join(f'<p:bldP spid="{s}" grpId="0"/>' for s in dict.fromkeys(builds))
    xml = (f'<p:timing {ns}><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
           f'<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
           f'<p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="indefinite"/>'
           f'<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
           f'<p:par><p:cTn id="4" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
           + "".join(pars) +
           f'</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>'
           f'</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
           f'<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
           f'</p:childTnLst></p:cTn></p:par></p:tnLst>' + (f'<p:bldLst>{bld}</p:bldLst>' if bld else "") + '</p:timing>')
    sld = slide._element
    for old in sld.findall(qn("p:timing")):
        sld.remove(old)
    node = etree.fromstring(xml)
    # timing goes after the transition (or clrMapOvr), before extLst
    after = sld.find(f"{{{MC}}}AlternateContent")
    if after is None:
        after = sld.find(qn("p:transition"))
    if after is None:
        after = sld.find(qn("p:clrMapOvr"))
    after.addnext(node)


def gradient(shape, stops, angle=90):
    """Linear gradient fill. stops = [(pos 0..1, "RRGGBB", opacity 0..1), ...]; angle 90 = top to bottom."""
    spPr = shape._element.spPr
    for tag in ("a:solidFill", "a:noFill", "a:gradFill", "a:blipFill", "a:pattFill"):
        for e in spPr.findall(qn(tag)):
            spPr.remove(e)
    gs = "".join(f'<a:gs pos="{int(p * 100000)}"><a:srgbClr val="{c}"><a:alpha val="{int(o * 100000)}"/></a:srgbClr></a:gs>'
                 for p, c, o in stops)
    g = etree.fromstring(f'<a:gradFill xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" rotWithShape="1">'
                         f'<a:gsLst>{gs}</a:gsLst><a:lin ang="{int(angle * 60000)}" scaled="0"/></a:gradFill>')
    geom = spPr.find(qn("a:prstGeom"))
    if geom is None:
        geom = spPr.find(qn("a:custGeom"))
    geom.addnext(g)
    return shape


def polyline(slide, pts, color, width=3.0, name=None):
    """Open line through [(x, y), ...] inches, no fill (arcs, data paths)."""
    fb = slide.shapes.build_freeform(Inches(pts[0][0]), Inches(pts[0][1]), scale=1.0)
    fb.add_line_segments([(Inches(x), Inches(y)) for x, y in pts[1:]], close=False)
    sh = fb.convert_to_shape()
    sh.fill.background(); sh.line.color.rgb = rgb(color); sh.line.width = Pt(width)
    sh.shadow.inherit = False
    return named(sh, name) if name else sh


def bezier(p0, p1, bend=0.25, n=28):
    """Points on a gentle quadratic curve from p0 to p1, bowed sideways by `bend` of its length."""
    (x0, y0), (x1, y1) = p0, p1
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = x1 - x0, y1 - y0
    cx, cy = mx - dy * bend, my + dx * bend
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1,
             (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1) for t in (i / n for i in range(n + 1))]


def add_fade(slide, dur=0.5):
    """Plain fade into this slide (for moves where Morph would pair unrelated shapes)."""
    ms = int(dur * 1000)
    xml = (f'<mc:AlternateContent xmlns:mc="{MC}"><mc:Choice xmlns:p14="{P14}" Requires="p14">'
           f'<p:transition xmlns:p="{PNS}" xmlns:p14="{P14}" spd="med" p14:dur="{ms}"><p:fade/></p:transition></mc:Choice>'
           f'<mc:Fallback><p:transition xmlns:p="{PNS}" spd="med"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>')
    sld = slide._element
    for old in sld.findall(qn("p:transition")) + sld.findall(f"{{{MC}}}AlternateContent"):
        sld.remove(old)
    anchor = sld.find(qn("p:clrMapOvr"))
    if anchor is None:
        anchor = sld.find(qn("p:cSld"))
    anchor.addnext(etree.fromstring(xml))


def scale_about(shape, k, cx, cy):
    """Resize a shape by k about the point (cx, cy) inches (keeps adjustments, so a donut's hole scales too)."""
    l, t, w, h = (v / 914400 for v in (shape.left, shape.top, shape.width, shape.height))
    shape.left, shape.top = Inches(cx + (l - cx) * k), Inches(cy + (t - cy) * k)
    shape.width, shape.height = Inches(w * k), Inches(h * k)
    return shape
