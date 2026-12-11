"""arch-diagram: one spec file in, three matching outputs (live HTML, PNG, editable PPTX).

    python archdiag.py check <spec.json>
    python archdiag.py build <spec.json> [--only html,png,pptx] [--no-render]

The layout is computed from the spec (stages left to right, typed rows dropping down below them),
never hand-placed, so all three outputs share one set of coordinates: inches on a 13.333 x 7.5 slide.
Settings come from personal-config.json next to the skill (see config.example.json); without it the
bundled icons/ folder and the default navy look are used. Arrow and loop ideas are borrowed from
konraddzbik/architecture-diagram-skill (MIT); the look is our own.
"""
import argparse
import glob
import html
import json
import os
import re
import shutil
import subprocess  # noqa: S404 - runs a local browser and PowerPoint to render our own files
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


def load_config():
    cfg = {"icons_dir": str(SKILL / "icons"), "browser": "", "look": {}}
    p = SKILL / "personal-config.json"
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf-8")))
    return cfg


CFG = load_config()
ICONS = Path(os.path.expandvars(os.path.expanduser(CFG["icons_dir"])))

# The look (hex, no #). Override any of these with "look" in personal-config.json.
LOOK = {
    "navy": "152C6F", "blue": "1F5A94", "teal": "467886", "mint": "EEF6F4", "lightblue": "EAF1F8",
    "ink": "1F2D2B", "muted": "5C6B69", "band": "F5F7FA", "white": "FFFFFF", "orange": "E8871E",
    "red": "B23B3B", "stage_sub": "C9D6EA", "font": "Aptos",
}
LOOK.update(CFG.get("look", {}))
C = LOOK


def kinds():
    """Row kind -> (node fill, border, icon colour)."""
    return {
        "sub": (C["mint"], C["teal"], C["teal"]),
        "script": (C["lightblue"], C["blue"], C["blue"]),
        "you": (C["white"], C["navy"], C["navy"]),
        "later": (C["white"], C["muted"], C["muted"]),
    }


def pills():
    """Status -> (text, fill, ink)."""
    return {"build": ("Build", C["orange"], C["white"]), "decide": ("Decide", C["red"], C["white"]),
            "later": ("Later", C["white"], C["muted"])}


# Geometry, in inches
W, H = 13.333, 7.5
LM, LABEL_W, GRID_X, GAP = 0.35, 0.95, 1.38, 0.2
STAGE_Y, STAGE_H = 1.25, 1.08
ROW_Y0, ROW_H, ROW_GAP = 2.62, 0.9, 0.18
SPINE_DX, NODE_DX = 0.08, 0.16
LEGEND_Y = 6.95
PAD = 0.11  # text inset on each side of a box


# ---------- fonts and text fitting ----------
def font_file(bold):
    from PIL import ImageFont
    style = "Bold" if bold else "Regular"
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/FontCache/4/CloudFonts" / C["font"]
    for f in glob.glob(str(base / "*.ttf")):
        try:
            if ImageFont.truetype(f, 12).getname()[1] == style:
                return f
        except OSError:
            continue
    fallbacks = ["C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf"] if bold else \
                ["C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"]
    for f in fallbacks:
        try:
            ImageFont.truetype(f, 12)
            return f
        except OSError:
            continue
    sys.exit(f"No font found to measure text ({C['font']}, Segoe UI or DejaVu Sans)")


_FONTS = {}


def measure(t, pt, bold=False):
    """Width of text t in inches at pt points."""
    from PIL import ImageFont
    if (pt, bold) not in _FONTS:
        _FONTS[(pt, bold)] = ImageFont.truetype(font_file(bold), int(pt * 10))
    return _FONTS[(pt, bold)].getlength(t) / 10 / 72


def wrap(t, pt, width, bold=False):
    """Greedy word wrap of t into lines no wider than width inches. A long name may also break after "_"."""
    lines, cur = [], ""
    for word in re.sub(r"_(?=\w)", "_\u200b", t).replace("\u200b", "\u200b ").split(" "):
        if not word:
            continue
        sep = "" if cur.endswith("\u200b") else " "
        trial = (cur + sep + word).strip()
        if cur and measure(trial, pt, bold) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return [ln.replace("\u200b", "") for ln in lines]


# ---------- layout ----------
def layout(spec):
    """Pipeline layout (the default): stages across, typed rows of nodes dropping down."""
    stages, rows = spec["stages"], spec["rows"]
    n = len(stages)
    cw = (W - LM - GRID_X - GAP * (n - 1)) / n
    row_y = {r["id"]: ROW_Y0 + i * (ROW_H + ROW_GAP) for i, r in enumerate(rows)}
    row_kind = {r["id"]: r.get("kind", r["id"]) for r in rows}
    boxes, lines = [], []
    sb = STAGE_Y + STAGE_H
    for si, st in enumerate(stages):
        cx = GRID_X + si * (cw + GAP)
        boxes.append({"id": st["id"], "type": "stage", "si": si, "x": cx, "y": STAGE_Y, "w": cw, "h": STAGE_H,
                      "n": si + 1, "label": st["label"], "sub": st.get("sub", ""), "icon": st.get("icon", "circle"),
                      "detail": st.get("detail", ""), "req": st.get("req", ""), "status": st.get("status"),
                      "lines": wrap(st["label"], 14, cw - 2 * PAD, True), "sub_lines": wrap(st.get("sub", ""), 12, cw - 2 * PAD)})
        nodes = sorted(st.get("nodes", []), key=lambda d: row_y.get(d["row"], 99))
        for ni, nd in enumerate(nodes):
            ny = row_y[nd["row"]]
            b = {"id": nd.get("id", f"{st['id']}-{ni + 1}"), "type": "node", "si": si, "kind": row_kind[nd["row"]],
                 "x": cx + NODE_DX, "y": ny, "w": cw - NODE_DX, "h": ROW_H, "label": nd["label"],
                 "icon": nd.get("icon", "circle"), "detail": nd.get("detail", ""), "status": nd.get("status"),
                 "loop": nd.get("loop"), "row": nd["row"]}
            b["lines"] = wrap(b["label"], 12, b["w"] - 2 * PAD, True)
            boxes.append(b)
            my = ny + ROW_H / 2
            lines.append({"pts": [(cx + SPINE_DX, my), (b["x"], my)], "arrow": True, "color": C["navy"], "w": 1.25, "si": si})
            if nd.get("loop"):  # out the right side, up, and back into the bottom of the stage card
                xr, xi = cx + cw + 0.07, cx + cw - 0.28
                lines.append({"pts": [(b["x"] + b["w"], my), (xr, my), (xr, sb + 0.14), (xi, sb + 0.14), (xi, sb)],
                              "arrow": True, "color": C["orange"], "w": 1.5, "si": si})
        if nodes:
            last = row_y[nodes[-1]["row"]] + ROW_H / 2
            lines.insert(0, {"pts": [(cx + SPINE_DX, sb), (cx + SPINE_DX, last)], "arrow": False,
                             "color": C["navy"], "w": 1.25, "si": si})
        if si < n - 1:
            link = next((lk for lk in spec.get("links", []) if lk.get("from") == st["id"]), {})
            my = STAGE_Y + STAGE_H / 2
            lines.append({"pts": [(cx + cw, my), (cx + cw + GAP, my)], "arrow": True, "color": C["navy"], "w": 2,
                          "dash": bool(link.get("dash")), "si": si})
    legend_y = min(LEGEND_Y, ROW_Y0 + len(rows) * (ROW_H + ROW_GAP) + 0.05)
    return {"cw": cw, "boxes": boxes, "lines": lines, "row_y": row_y, "rows": rows, "legend_y": legend_y}


# ---------- checks ----------
def check_spec(spec):
    """Structural errors that would stop layout() from working."""
    errs = []
    known = kinds()
    if len(spec.get("rows", [])) > 4:
        errs.append(f"{len(spec['rows'])} rows; at most 4 fit above the legend")
    for r in spec.get("rows", []):
        if r.get("kind", r["id"]) not in known:
            errs.append(f"row {r['id']}: unknown kind {r.get('kind', r['id'])!r} (use {', '.join(known)})")
    row_ids = {r["id"] for r in spec.get("rows", [])}
    if not 2 <= len(spec.get("stages", [])) <= 8:
        errs.append("use 2 to 8 stages; split a longer run into an overview plus zoomed diagrams")
    for st in spec.get("stages", []):
        for nd in st.get("nodes", []):
            if nd.get("row") not in row_ids:
                errs.append(f"{st['id']}: node {nd.get('label')!r} names unknown row {nd.get('row')!r}")
            if nd.get("status") and nd["status"] not in pills():
                errs.append(f"{st['id']}: node {nd.get('label')!r} has unknown status {nd['status']!r}")
    return errs


def check(spec, lay):
    errs, warns = [], []
    for b in lay["boxes"]:
        lab = b["label"]
        if not lab[:1].isupper() and not re.match(r"^[\w.-]+\.\w+$", lab.split()[0]):
            errs.append(f"{b['id']}: label should start with a capital (file names excepted): {lab!r}")
        if len(lab.split()) > 5:
            warns.append(f"{b['id']}: label is {len(lab.split())} words (aim for 2 to 5): {lab!r}")
        if not (ICONS / f"{b['icon']}.svg").exists():
            errs.append(f"{b['id']}: no icon named {b['icon']!r} in {ICONS}")
        if b["type"] == "stage":
            if len(b["lines"]) > 1 or measure(lab, 14, True) > b["w"] - 2 * PAD:
                errs.append(f"{b['id']}: stage name doesn't fit on one line: {lab!r}")
            if len(b["sub_lines"]) > 2 or any(measure(ln, 12) > b["w"] - 2 * PAD for ln in b["sub_lines"]):
                errs.append(f"{b['id']}: stage subline over 2 lines: {b['sub']!r}")
        else:
            lines = b["lines"]
            if len(lines) > 2:
                errs.append(f"{b['id']}: label over 2 lines at this width: {lab!r}")
            if any(measure(ln, 12, True) > b["w"] - 2 * PAD for ln in lines):
                errs.append(f"{b['id']}: a word in the label is too wide for the box: {lab!r}")
            if b.get("loop") and len(lines) > 1:
                errs.append(f"{b['id']}: a node with a loop note needs a one-line label: {lab!r}")
            if b.get("loop") and measure("↻ " + b["loop"], 12) + 0.08 > b["w"] - 2 * PAD:
                errs.append(f"{b['id']}: loop note doesn't fit on one line: {b['loop']!r}")
        if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > W + 1e-6 or b["y"] + b["h"] > LEGEND_Y:
            errs.append(f"{b['id']}: off the slide or into the legend")
    bx = lay["boxes"]
    for i, a in enumerate(bx):
        for c in bx[i + 1:]:
            if a["x"] < c["x"] + c["w"] and c["x"] < a["x"] + a["w"] and a["y"] < c["y"] + c["h"] and c["y"] < a["y"] + a["h"]:
                errs.append(f"overlap: {a['id']} and {c['id']}")
    seen = {}
    for b in bx:
        if b["type"] == "node":
            key = (b["si"], b["row"])
            if key in seen:
                errs.append(f"{b['id']} and {seen[key]}: two nodes in one cell (stage {b['si'] + 1}, row {b['row']})")
            seen[key] = b["id"]
    if not spec.get("title", "")[:1].isupper():
        errs.append("title should start with a capital")
    return errs, warns


# ---------- HTML (live) ----------
PX = 96


def svg_icon(name, color, size):
    s = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S).replace("currentColor", "#" + color)
    return re.sub(r'width="24"\s+height="24"', f'width="{size}" height="{size}"', s, count=1)


def pill_html(status):
    if status not in pills():
        return ""
    t, fill, ink = pills()[status]
    border = f"1px dashed #{C['muted']}" if status == "later" else f"1px solid #{fill}"
    return f'<span class="pill" style="background:#{fill};color:#{ink};border:{border}">{t}</span>'


def render_html(spec, lay, out):
    def p(v):
        return f"{v * PX:.1f}px"
    k = kinds()
    els = []
    for r in lay["rows"]:
        y = lay["row_y"][r["id"]]
        els.append(f'<div class="band" style="left:{p(LM - 0.05)};top:{p(y - 0.06)};width:{p(W - 2 * LM + 0.1)};height:{p(ROW_H + 0.12)}"></div>')
        els.append(f'<div class="rowlab" style="left:{p(LM)};top:{p(y)};width:{p(LABEL_W)};height:{p(ROW_H)}">{html.escape(r["label"])}</div>')
    stage_label = html.escape(spec.get("stage_label", "Main agent"))
    els.append(f'<div class="rowlab" style="left:{p(LM)};top:{p(STAGE_Y)};width:{p(LABEL_W)};height:{p(STAGE_H)}">{stage_label}</div>')
    svg = [f'<svg class="wires" width="{W * PX:.0f}" height="{H * PX:.0f}" viewBox="0 0 {W * PX:.0f} {H * PX:.0f}"><defs>']
    for col in sorted({ln["color"] for ln in lay["lines"]}):
        svg.append(f'<marker id="a{col}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="#{col}"/></marker>')
    svg.append("</defs>")
    for ln in lay["lines"]:
        pts = " ".join(f"{x * PX:.1f},{y * PX:.1f}" for x, y in ln["pts"])
        dash = ' stroke-dasharray="6 4"' if ln.get("dash") else ""
        mk = f' marker-end="url(#a{ln["color"]})"' if ln["arrow"] else ""
        svg.append(f'<polyline data-si="{ln["si"]}" points="{pts}" fill="none" stroke="#{ln["color"]}" stroke-width="{ln["w"] * 1.33:.2f}" stroke-linejoin="round"{dash}{mk}/>')
    svg.append("</svg>")
    els.append("".join(svg))
    for b in lay["boxes"]:
        data = html.escape(json.dumps({key: b.get(key) for key in ("label", "sub", "detail", "status", "loop", "req", "type")}))
        pos = f'left:{p(b["x"])};top:{p(b["y"])};width:{p(b["w"])};height:{p(b["h"])}'
        if b["type"] == "stage":
            els.append(
                f'<div class="box stage" data-si="{b["si"]}" data-info="{data}" style="{pos}">'
                f'<div class="top"><span class="num">{b["n"]}</span>{svg_icon(b["icon"], C["white"], 20)}{pill_html(b.get("status"))}</div>'
                f'<div class="sname">{html.escape(b["label"])}</div><div class="ssub">{"<br>".join(map(html.escape, b["sub_lines"]))}</div></div>')
        else:
            fill, line, ic = k[b["kind"]]
            style = "dashed" if b["kind"] == "later" or b.get("status") == "later" else "solid"
            loop = f'<div class="loop">↻ {html.escape(b["loop"])}</div>' if b.get("loop") else ""
            els.append(
                f'<div class="box node" data-si="{b["si"]}" data-info="{data}" style="{pos};background:#{fill};border:1.5px {style} #{line}">'
                f'<div class="top">{svg_icon(b["icon"], ic, 18)}{pill_html(b.get("status"))}</div>'
                f'<div class="nlab">{"<br>".join(map(html.escape, b["lines"]))}</div>{loop}</div>')
    leg = [f'<span><i class="sw" style="background:#{C["navy"]}"></i>{stage_label}</span>']
    for r in lay["rows"]:
        fill, line, _ = k[r.get("kind", r["id"])]
        leg.append(f'<span><i class="sw" style="background:#{fill};border:1.5px solid #{line}"></i>{html.escape(r.get("legend", r["label"]))}</span>')
    leg += [pill_html(s) for s in ("build", "decide", "later")]
    leg.append(f'<span style="color:#{C["muted"]}">No pill: works today</span><span style="color:#{C["orange"]}">↻ Loops back</span>')
    els.append(f'<div class="legend" style="left:{p(LM)};top:{p(lay['legend_y'])};width:{p(W - 2 * LM)}">{"".join(leg)}</div>')
    page = HTML_TEMPLATE
    for key, val in {"TITLE": html.escape(spec["title"]), "SENTENCE": html.escape(spec.get("sentence", "")),
                     "WPX": f"{W * PX:.0f}", "HPX": f"{H * PX:.0f}", "LMPX": f"{LM * PX:.0f}",
                     "N": str(len(spec["stages"])), "FONT": C["font"],
                     "FONTREG": Path(font_file(False)).resolve().as_uri(),
                     "FONTBOLD": Path(font_file(True)).resolve().as_uri()}.items():
        page = page.replace("%" + key + "%", val)
    for key, val in C.items():
        page = page.replace("%" + key + "%", val)
    out.write_text(page.replace("%BODY%", "\n".join(els)), encoding="utf-8")


HTML_TEMPLATE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%TITLE%</title>
<style>
@font-face{font-family:ADFont;src:url("%FONTREG%");font-weight:400}
@font-face{font-family:ADFont;src:url("%FONTBOLD%");font-weight:700}
body{margin:0;background:#fff;color:#%ink%;font-family:ADFont,"%FONT%","Segoe UI",system-ui,sans-serif}
.bar{display:flex;gap:10px;align-items:center;padding:10px 16px;border-bottom:1px solid #e3e7ee;font-size:14px}
.bar button{font:inherit;padding:5px 12px;border-radius:6px;border:1px solid #%navy%;background:#fff;color:#%navy%;cursor:pointer}
.bar button.on{background:#%navy%;color:#fff}
.fit{width:100%;overflow:hidden}
.canvas{position:relative;width:%WPX%px;height:%HPX%px;transform-origin:0 0}
.t1{position:absolute;left:%LMPX%px;top:24px;font-size:32px;font-weight:700;color:#%navy%}
.t2{position:absolute;left:%LMPX%px;top:72px;font-size:17px;color:#%muted%}
.band{position:absolute;background:#%band%;border-radius:8px}
.rowlab{position:absolute;display:flex;align-items:center;font-size:16px;font-weight:700;color:#%navy%;line-height:1.15}
.wires{position:absolute;left:0;top:0;pointer-events:none}
.box{position:absolute;box-sizing:border-box;border-radius:8px;padding:7px 9px;white-space:nowrap;cursor:pointer;transition:opacity .25s,box-shadow .2s}
.box:hover{box-shadow:0 0 0 3px #%blue%55}
.stage{background:#%navy%;color:#fff}
.top{display:flex;align-items:center;gap:6px;height:24px}
.num{width:24px;height:24px;border-radius:50%;background:#fff;color:#%navy%;font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center}
.pill{margin-left:auto;font-size:14px;font-weight:700;border-radius:999px;padding:0 8px;line-height:20px}
.sname{font-size:19px;font-weight:700;margin-top:6px;white-space:nowrap}
.ssub{font-size:16px;color:#%stage_sub%;line-height:1.2;margin-top:2px}
.nlab{font-size:16px;font-weight:700;line-height:1.2;margin-top:6px}
.loop{font-size:16px;color:#%orange%;margin-top:3px;white-space:nowrap}
.legend{position:absolute;display:flex;flex-wrap:wrap;gap:16px;align-items:center;font-size:16px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend .pill{margin:0}
.sw{display:inline-block;width:16px;height:16px;border-radius:4px;box-sizing:border-box}
.dim .box:not(.lit),.dim polyline:not(.lit){opacity:.15}
.panel{margin:12px 16px 30px;padding:14px 16px;border:1px solid #d9dee7;border-radius:10px;max-width:900px;font-size:15px;line-height:1.5}
.panel h3{margin:0 0 4px;color:#%navy%;font-size:17px}
.static .bar,.static .panel{display:none}
</style></head><body>
<div class="bar"><button id="play">Play</button><button id="prev">Back</button><button id="next">Next</button><button id="all" class="on">Show all</button><span id="where" style="color:#%muted%"></span><span style="margin-left:auto;color:#%muted%">Click any box for its detail</span></div>
<div class="fit" id="fit"><div class="canvas" id="cv">
<div class="t1">%TITLE%</div><div class="t2">%SENTENCE%</div>
%BODY%
</div></div>
<div class="panel" id="panel"><h3>Click a box</h3><div>Each box holds the full detail behind its short label.</div></div>
<script>
const N=%N%, cv=document.getElementById('cv'), fit=document.getElementById('fit');
if(location.search.includes('static')) document.body.classList.add('static');
function scale(){const s=Math.min(1,fit.clientWidth/%WPX%);cv.style.transform='scale('+s+')';fit.style.height=(%HPX%*s)+'px';}
addEventListener('resize',scale);scale();
let cur=-1,timer=null;
const esc=s=>String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;');
const STATUS={build:'Needs building',decide:'Undecided',later:'Later'};
function detail(b){const d=JSON.parse(b.dataset.info);
 document.getElementById('panel').innerHTML='<h3>'+esc(d.label)+'</h3>'+(d.sub?'<div style="color:#%muted%">'+esc(d.sub)+'</div>':'')+
 (d.req?'<div><b>Covers:</b> '+esc(d.req)+'</div>':'')+'<p>'+esc(d.detail)+'</p>'+
 (d.loop?'<div style="color:#%orange%">↻ '+esc(d.loop)+'</div>':'')+'<div><b>Status:</b> '+(STATUS[d.status]||'Works today')+'</div>';}
function show(i){cur=i;document.getElementById('all').classList.toggle('on',i<0);cv.classList.toggle('dim',i>=0);
 cv.querySelectorAll('[data-si]').forEach(e=>e.classList.toggle('lit',+e.dataset.si===i));
 document.getElementById('where').textContent=i<0?'':('Step '+(i+1)+' of '+N);
 const s=cv.querySelector('.stage[data-si="'+i+'"]');if(s)detail(s);}
function stop(){clearInterval(timer);timer=null;document.getElementById('play').textContent='Play';}
document.getElementById('next').onclick=()=>{stop();show((cur+1)%N);};
document.getElementById('prev').onclick=()=>{stop();show((cur-1+N)%N);};
document.getElementById('all').onclick=()=>{stop();show(-1);};
document.getElementById('play').onclick=e=>{if(timer){stop();return;}e.target.textContent='Pause';show(0);
 timer=setInterval(()=>{if(cur>=N-1){stop();return;}show(cur+1);},2200);};
cv.querySelectorAll('.box').forEach(b=>b.onclick=()=>detail(b));
</script></body></html>"""


# ---------- PNG ----------
def find_browser():
    cands = [CFG.get("browser"), shutil.which("msedge"), shutil.which("chrome"), shutil.which("google-chrome"),
             shutil.which("chromium"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    for c in cands:
        if c and Path(c).exists():
            return c
    sys.exit('No Edge or Chrome found for the PNG; set "browser" in personal-config.json')


def render_png(html_path, out):
    url = html_path.resolve().as_uri() + "?static"
    profile = Path(tempfile.gettempdir()) / "archdiag-browser"
    subprocess.run([find_browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",  # noqa: S603
                    "--force-device-scale-factor=2", f"--window-size={W * PX:.0f},{H * PX:.0f}",
                    "--virtual-time-budget=4000", f"--screenshot={out}", url],
                   check=True, capture_output=True, timeout=120)


# ---------- PPTX (editable) ----------
def icon_png(name, color):
    """Rasterise one icon to a cached PNG in one colour (python-pptx can't place SVG)."""
    import pymupdf
    cache = Path(tempfile.gettempdir()) / "archdiag-icons"
    cache.mkdir(exist_ok=True)
    out = cache / f"{name}_{color}.png"
    if not out.exists():
        svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", "#" + color)
        doc = pymupdf.open(stream=svg.encode(), filetype="svg")
        doc[0].get_pixmap(matrix=pymupdf.Matrix(256 / 24, 256 / 24), alpha=True).save(str(out))
    return str(out)


def render_pptx(spec, lay, out, render=True):
    from lxml import etree
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    s = prs.slides.add_slide(prs.slide_layouts[6])

    def box(x, y, w, h, fill=None, line=None, dash=False, radius=0.08, oval=False):
        shp = s.shapes.add_shape(MSO_SHAPE.OVAL if oval else MSO_SHAPE.ROUNDED_RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
        if not oval:
            shp.adjustments[0] = radius
        if fill:
            shp.fill.solid()
            shp.fill.fore_color.rgb = RGBColor.from_string(fill)
        else:
            shp.fill.background()
        if line:
            shp.line.color.rgb = RGBColor.from_string(line)
            shp.line.width = Pt(1.25)
            if dash:
                shp.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        return shp

    def text(x, y, w, h, t, size=12, color=None, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, wrap=True):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = wrap
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.04)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        for i, part in enumerate(t.split("\n")):
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            par.alignment = align
            r = par.add_run()
            r.text = part
            r.font.size, r.font.bold, r.font.name = Pt(size), bold, C["font"]
            r.font.color.rgb = RGBColor.from_string(color or C["ink"])
        return tb

    def seg(x1, y1, x2, y2, color, w, dash=False, head=False):
        c = s.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb = RGBColor.from_string(color)
        c.line.width = Pt(w)
        if dash:
            c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        if head:
            e = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))  # noqa: SLF001 - python-pptx has no API for arrowheads
            e.set("type", "triangle")
            e.set("w", "med")
            e.set("len", "med")

    def pic(path, cx, cy, d):
        s.shapes.add_picture(path, Inches(cx - d / 2), Inches(cy - d / 2), Inches(d), Inches(d))

    def pill(x_right, y, status):
        if status not in pills():
            return 0
        t, fill, ink = pills()[status]
        pw = measure(t, 11, True) + 0.18
        b = box(x_right - pw, y, pw, 0.22, fill, line=C["muted"] if status == "later" else fill,
                dash=status == "later", radius=0.5)
        tf = b.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        r = tf.paragraphs[0].add_run()
        r.text = t
        r.font.size, r.font.bold, r.font.name = Pt(11), True, C["font"]
        r.font.color.rgb = RGBColor.from_string(ink)
        return pw

    k = kinds()
    text(LM, 0.22, W - 2 * LM, 0.5, spec["title"], 24, C["navy"], bold=True)
    if spec.get("sentence"):
        text(LM, 0.72, W - 2 * LM, 0.35, spec["sentence"], 13, C["muted"])
    for r in lay["rows"]:
        y = lay["row_y"][r["id"]]
        box(LM - 0.05, y - 0.06, W - 2 * LM + 0.1, ROW_H + 0.12, C["band"])
        text(LM, y, LABEL_W, ROW_H, r["label"], 12, C["navy"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(LM, STAGE_Y, LABEL_W, STAGE_H, spec.get("stage_label", "Main agent"), 12, C["navy"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
    for b in lay["boxes"]:
        if b["type"] == "stage":
            box(b["x"], b["y"], b["w"], b["h"], C["navy"])
            box(b["x"] + 0.08, b["y"] + 0.07, 0.26, 0.26, C["white"], oval=True)
            text(b["x"] + 0.08, b["y"] + 0.07, 0.26, 0.26, str(b["n"]), 12, C["navy"], bold=True,
                 align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            pic(icon_png(b["icon"], C["white"]), b["x"] + 0.52, b["y"] + 0.2, 0.22)
            pill(b["x"] + b["w"] - 0.08, b["y"] + 0.09, b.get("status"))
            text(b["x"] + 0.06, b["y"] + 0.4, b["w"] - 0.12, 0.28, b["label"], 14, C["white"], bold=True, wrap=False)
            text(b["x"] + 0.06, b["y"] + 0.64, b["w"] - 0.12, 0.42, "\n".join(b["sub_lines"]), 12, C["stage_sub"], wrap=False)
        else:
            fill, line, ic = k[b["kind"]]
            box(b["x"], b["y"], b["w"], b["h"], fill, line=line, dash=b["kind"] == "later" or b.get("status") == "later")
            pic(icon_png(b["icon"], ic), b["x"] + 0.2, b["y"] + 0.19, 0.2)
            pill(b["x"] + b["w"] - 0.08, b["y"] + 0.08, b.get("status"))
            text(b["x"] + 0.06, b["y"] + 0.33, b["w"] - 0.12, 0.4, "\n".join(b["lines"]), 12, C["ink"], bold=True, wrap=False)
            if b.get("loop"):
                text(b["x"] + 0.06, b["y"] + b["h"] - 0.27, b["w"] - 0.12, 0.24, "↻ " + b["loop"], 12, C["orange"], wrap=False)
    for ln in lay["lines"]:
        pts = ln["pts"]
        for i in range(len(pts) - 1):
            seg(*pts[i], *pts[i + 1], ln["color"], ln["w"], ln.get("dash", False), head=ln["arrow"] and i == len(pts) - 2)
    x, y = LM, lay["legend_y"] + 0.05
    items = [(C["navy"], C["navy"], spec.get("stage_label", "Main agent"))]
    items += [(k[r.get("kind", r["id"])][0], k[r.get("kind", r["id"])][1], r.get("legend", r["label"])) for r in lay["rows"]]
    for fill, line, t in items:
        box(x, y + 0.03, 0.17, 0.17, fill, line=line, radius=0.15)
        tw = measure(t, 12) + 0.12
        text(x + 0.2, y - 0.03, tw, 0.28, t, 12, wrap=False)
        x += 0.2 + tw + 0.18
    for st in ("build", "decide", "later"):
        x += pill(x + measure(pills()[st][0], 11, True) + 0.18, y + 0.01, st) + 0.14
    for t, col in (("No pill: works today", C["muted"]), ("↻ Loops back", C["orange"])):
        tw = measure(t, 12) + 0.12
        text(x, y - 0.03, tw, 0.28, t, 12, col, wrap=False)
        x += tw + 0.14
    prs.save(out)
    if render and os.name == "nt":
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",  # noqa: S603, S607
                        str(SKILL / "bin" / "render_pptx.ps1"), "-File", str(out),
                        "-OutDir", str(out.parent / f"{out.stem}-renders")], check=True, capture_output=True, timeout=180)


# ---------- CLI ----------
# ---------- trace: does the diagram match its source document? ----------
SKIP_KEYS = {"steps", "rows", "links", "bands", "requirements", "edges", "groups"}


def drawn_elements(spec):
    """Every labelled box in the spec (stages, nodes, items, top, files, needs), with its path for messages."""
    out = []
    def walk(obj, path):
        if isinstance(obj, dict):
            if "label" in obj and path:
                out.append((path, obj))
            for k, v in obj.items():
                if k not in SKIP_KEYS:
                    walk(v, f"{path}/{obj.get('id', k)}" if path else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{path}[{i}]")
    walk({k: v for k, v in spec.items() if k not in SKIP_KEYS}, "")
    return out


def trace(spec):
    """Map the source's requirements to the boxes that draw them.
    Fails: a requirement with no box (unless marked "drawn": false with a "why"), or a box naming an unknown one.
    Warns: a box traced to nothing (no "req" and no "src"), which may be an invention."""
    reqs = spec.get("requirements", [])
    if not reqs:
        return [], [], []
    ids = {r["id"] for r in reqs}
    hits = {r["id"]: [] for r in reqs}
    errs, warns = [], []
    # anything can carry "req" (a box, an arrow, a step); only boxes are asked to trace back
    def walk(obj):
        if isinstance(obj, dict):
            refs = obj.get("req", [])
            name = str(obj.get("label") or obj.get("text") or obj.get("id", "?")).replace("\n", " ")
            for r in [refs] if isinstance(refs, str) else refs:
                if r in ids:
                    hits[r].append(name)
                else:
                    errs.append(f"{name!r} names {r!r}, which isn't in requirements")
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
    walk({k: v for k, v in spec.items() if k != "requirements"})
    for _path, el in drawn_elements(spec):
        if not el.get("req") and not el.get("src"):
            warns.append(f"{el['label']!r} isn't traced to the source (add req or src, or cut it)")
    table = []
    for r in reqs:
        if r.get("drawn", True) is False:
            if not r.get("why"):
                errs.append(f"{r['id']}: left out on purpose needs a 'why'")
            table.append(f"{r['id']:<4} {r['text']}  ->  left out: {r.get('why', '')}")
        elif not hits[r["id"]]:
            errs.append(f"{r['id']} ({r['text']}) is in the source but not drawn")
            table.append(f"{r['id']:<4} {r['text']}  ->  MISSING")
        else:
            table.append(f"{r['id']:<4} {r['text']}  ->  {', '.join(hits[r['id']])}")
    return errs, warns, table


def engine(spec):
    """The module that lays out this spec: `system`, `architecture`, else this one (pipeline)."""
    kind = spec.get("layout", "pipeline")
    if kind in ("system", "architecture"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        if kind == "architecture":
            import architecture
            return architecture
        import system
        return system
    return sys.modules[__name__]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["build", "check", "trace"])
    ap.add_argument("spec")
    ap.add_argument("--only", default="html,png,pptx", help="comma list of html, png, pptx")
    ap.add_argument("--no-render", action="store_true", help="skip rendering the PPTX to PNG (needs PowerPoint)")
    a = ap.parse_args()
    sp = Path(a.spec).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    eng = engine(spec)
    errs = eng.check_spec(spec)
    warns = []
    if not errs:
        lay = eng.layout(spec)
        errs, warns = eng.check(spec, lay)
    t_errs, t_warns, table = trace(spec)
    errs, warns = errs + t_errs, warns + t_warns
    if a.cmd == "trace":
        print(f"source: {spec.get('source', '(none named)')}")
        print("\n".join(table) or "no requirements listed in the spec")
    for w in warns:
        print("WARN ", w)
    for e in errs:
        print("FAIL ", e)
    print(f"check: {len(errs)} fail, {len(warns)} warn")
    if a.cmd in ("check", "trace") or errs:
        sys.exit(1 if errs else 0)
    stem = sp.parent / sp.stem
    want = set(a.only.split(","))
    if want & {"html", "png"}:
        eng.render_html(spec, lay, stem.with_suffix(".html"))
        print("wrote", stem.with_suffix(".html"))
    if "png" in want:
        if eng is sys.modules[__name__]:
            render_png(stem.with_suffix(".html"), stem.with_suffix(".png"))
        else:
            eng.render_png(stem.with_suffix(".html"), stem.with_suffix(".png"), lay)
        print("wrote", stem.with_suffix(".png"))
    if "pptx" in want:
        eng.render_pptx(spec, lay, stem.with_suffix(".pptx"), render=not a.no_render)
        print("wrote", stem.with_suffix(".pptx"))

if __name__ == "__main__":
    main()
