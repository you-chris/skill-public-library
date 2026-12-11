"""The "system" layout: architecture and flow on one picture.

Stages run left to right inside the main band; each stage lists the pieces that do its work (the skill,
subagents, scripts, the person) and what it hands back. A top band holds the people and outside systems,
a files band holds what is read and written, and a needs band lists what the platform must support.
Arrows between bands are routed automatically (straight down/up where the boxes overlap, otherwise one
elbow through the gap). Every output uses the coordinates computed here, in px on a fixed-width canvas.
"""
import html
import json
import re
import subprocess  # noqa: S404 - runs a local browser and PowerPoint to render our own files
import tempfile
from pathlib import Path

import archdiag as ad

C = ad.C
W = 1100                      # canvas width, px
X0, GAP = 140, 14             # first stage column, gap between columns
BAND_X = 10
LABEL_X = 24
TOP_BOX_H, FILE_BOX_H, NEED_H = 84, 76, 76
ITEM_H, ITEM_STEP = 26, 31
SIDE_W = 290                  # step list column (HTML, PNG, PPTX)

KIND = {  # item kind -> (fill, border, icon), dashed border?
    "skill": ("FFFFFF", C["navy"], C["navy"], False),
    "sub": (C["mint"], C["teal"], C["teal"], False),
    "script": ("DCE8F5", C["blue"], C["blue"], False),
    "you": ("FFFFFF", C["muted"], C["muted"], True),
}
KIND_LEGEND = {"skill": "The skill itself", "sub": "Subagent", "script": "Script", "you": "You"}
PURPLE = C.get("purple", "6B5BA8")
STATUS = {"build": ("Build", C["orange"], "FFFFFF", C["orange"]), "decide": ("Decide", C["red"], "FFFFFF", C["red"]),
          "later": ("Later", "FFFFFF", C["muted"], C["muted"]), "works": ("Works", C["teal"], "FFFFFF", C["teal"])}
CARD_KIND = {**KIND, "file": ("FFFFFF", PURPLE, PURPLE, False)}
STATUS_WORDS = {"build": "Needs building", "decide": "Undecided", "later": "Later", "works": "Works today"}


def tw(t, px, bold=False):
    """Text width in px at a px font size."""
    return ad.measure(t, px * 0.75, bold) * 96


def pill_w(t, small):
    return tw(t, 10.5 if small else 12.5, True) + (12 if small else 18)


# ---------- layout ----------
def layout(spec):
    stages = spec["stages"]
    n = len(stages)
    cw = (W - 14 - X0 - GAP * (n - 1)) / n
    col = {st["id"]: X0 + i * (cw + GAP) for i, st in enumerate(stages)}
    order = {st["id"]: i for i, st in enumerate(stages)}
    els, bands = {}, []

    def span(item):
        a, b = item.get("span", [stages[0]["id"]] * 2)
        return col[a], col[b] + cw

    y = 62
    top = spec.get("top", [])
    if top:
        bands.append({"y": y, "h": TOP_BOX_H + 30, "label": spec.get("bands", {}).get("top", ["You"]), "color": C["navy"], "bg": "F5F7FA"})
        for t in top:
            x1, x2 = span(t)
            els[t["id"]] = {**t, "type": "top", "x": x1, "y": y + 16, "w": x2 - x1, "h": TOP_BOX_H}
        y += TOP_BOX_H + 30 + 24
    max_items = max(len(s.get("items", [])) for s in stages)
    any_loop = any(s.get("loop") for s in stages)
    sh = 44 + max_items * ITEM_STEP + (26 if any_loop else 0) + 40
    sy = y + 12
    bands.append({"y": y, "h": sh + 24, "label": spec.get("bands", {}).get("main", ["Main agent"]), "color": C["blue"], "bg": "F7FAFE"})
    for st in stages:
        els[st["id"]] = {**st, "type": "stage", "x": col[st["id"]], "y": sy, "w": cw, "h": sh, "si": order[st["id"]]}
    y += sh + 24 + 22
    files = spec.get("files", [])
    if files:
        bands.append({"y": y, "h": FILE_BOX_H + 24, "label": spec.get("bands", {}).get("files", ["Files"]), "color": PURPLE, "bg": "F8F7FC"})
        for f in files:
            x1, x2 = span(f)
            els[f["id"]] = {**f, "type": "file", "x": x1, "y": y + 12, "w": x2 - x1, "h": FILE_BOX_H}
        y += FILE_BOX_H + 24 + 20
    needs = []
    cards = spec.get("runtime") or spec.get("needs") or []
    if cards:
        k = len(cards)
        ncol = k if k <= 5 else (k + 1) // 2
        nrow = (k + ncol - 1) // ncol
        nw = (W - 14 - X0 - 10 * (ncol - 1)) / ncol
        nh = NEED_H + (8 if spec.get("runtime") else 0)
        bh = nrow * nh + (nrow - 1) * 18 + 32
        default = ["Runtime"] if spec.get("runtime") else ["Platform", "must support"]
        bands.append({"y": y, "h": bh, "label": spec.get("bands", {}).get("runtime", spec.get("bands", {}).get("needs", default)),
                      "color": C["muted"], "bg": "FAFAF7"})
        for i, nd in enumerate(cards):
            r, c = divmod(i, ncol)
            needs.append({**nd, "id": nd.get("id", f"rt{i}"), "x": X0 + c * (nw + 10), "y": y + 16 + r * (nh + 18), "w": nw, "h": nh})
        y += bh + 8
    H = y
    lines = []
    for i in range(n - 1):  # stage to stage
        a = els[stages[i]["id"]]
        lines.append({"pts": [(a["x"] + cw, sy + 22), (a["x"] + cw + GAP, sy + 22)], "color": C["navy"], "steps": stages[i + 1].get("steps", []),
                      "kind": "flow"})
    lines += route_links(spec.get("links", []), els)
    lay = {"W": W, "H": H, "cw": cw, "sh": sh, "sy": sy, "els": els, "bands": bands, "needs": needs, "lines": lines, "stages": stages}
    place_labels(lay)
    return lay


def badge_zone(e):
    k = len(e.get("steps", []))
    return (e["x"] + e["w"] - 26 - (k - 1) * 22, e["x"] + e["w"]) if k else None


def route_links(links, els):
    """Straight vertical arrows where the two boxes overlap across a gap, else one elbow through the gap;
    side-by-side boxes in one band get a horizontal arrow. Slots in a gap are spread apart."""
    out, used = [], {}
    def ranges(a, b):
        lo, hi = max(a["x"], b["x"]) + 18, min(a["x"] + a["w"], b["x"] + b["w"]) - 18
        return lo, hi
    def free(lo, hi, gap_key, avoid, prefer=None):
        cands = [lo + i * 6 for i in range(int((hi - lo) / 6) + 1)] or [(lo + hi) / 2]
        cands = [c for c in cands if not any(z and z[0] - 6 <= c <= z[1] + 6 for z in avoid)] or cands
        taken = used.setdefault(gap_key, [])
        target = (lo + hi) / 2 if prefer is None else prefer
        clear = [c for c in cands if all(abs(c - t) >= 40 for t in taken)]
        best = min(clear, key=lambda c: abs(c - target)) if clear else max(cands, key=lambda c: min(abs(c - t) for t in taken))
        taken.append(best)
        return best
    elbows = {}
    items = sorted(links, key=lambda lk: (ranges(els[lk["from"]], els[lk["to"]])[1] - ranges(els[lk["from"]], els[lk["to"]])[0]), reverse=True)
    for lk in items:
        a, b = els[lk["from"]], els[lk["to"]]
        color = C["orange"] if lk.get("style") == "loop" else (PURPLE if "file" in (a["type"], b["type"]) else C["navy"])
        base = {"color": color, "steps": lk.get("steps", []), "label": lk.get("label", ""), "dash": lk.get("style") == "loop", "kind": "link",
                "ends": (lk["from"], lk["to"])}
        if a["type"] == b["type"] and a["type"] in ("top", "file"):  # side by side
            left, right = (a, b) if a["x"] < b["x"] else (b, a)
            yy = a["y"] + (a["h"] * 0.32 if a is left else a["h"] * 0.68)
            x1, x2 = left["x"] + left["w"], right["x"]
            pts = [(x1, yy), (x2, yy)] if a is left else [(x2, yy), (x1, yy)]
            out.append({**base, "pts": pts, "lab": (None if not base["label"] else ((x1 + x2) / 2, yy - 6, "middle"))})
            continue
        upper, lower = (a, b) if a["y"] < b["y"] else (b, a)
        y1, y2 = upper["y"] + upper["h"], lower["y"]
        gap_key = round(y1)
        lo, hi = ranges(a, b)
        ya = a["y"] + a["h"] if a is upper else a["y"]
        yb = b["y"] if b is lower else b["y"] + b["h"]
        if hi > lo:
            x = free(lo, hi, gap_key, [badge_zone(lower)])
            out.append({**base, "pts": [(x, ya), (x, yb)], "lab": (x, (y1 + y2) / 2 + 5, "side")})
        else:  # one elbow; each end hugs the side facing the other box, each elbow gets its own height
            bc, ac = b["x"] + b["w"] / 2, a["x"] + a["w"] / 2
            xa = free(a["x"] + 18, a["x"] + a["w"] - 18, gap_key, [badge_zone(a)] if a is lower else [], prefer=bc)
            xb = free(b["x"] + 18, b["x"] + b["w"] - 18, gap_key, [badge_zone(b)] if b is lower else [], prefer=ac)
            k = elbows.setdefault(gap_key, 0)
            elbows[gap_key] += 1
            ym = y1 + 12 + 14 * k
            out.append({**base, "pts": [(xa, ya), (xa, ym), (xb, ym), (xb, yb)], "lab": ((xa + xb) / 2, ym + 15, "middle")})
    return out


def _label_box(x, y, anc, w, h=13):
    left = x if anc == "start" else (x - w / 2 if anc == "middle" else x - w)
    return (left - 2, y - h + 2, left + w + 2, y + 4)


def _boxes_hit(r, q):
    return r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3]


def place_labels(lay):
    """Give every arrow label the first spot that touches no box, badge, arrow or other label."""
    solid = [(e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"]) for e in lay["els"].values()]
    for e in lay["els"].values():
        k = len(e.get("steps", []))
        if k:
            solid.append((e["x"] + e["w"] - 26 - (k - 1) * 22, e["y"] - 12, e["x"] + e["w"], e["y"] + 12))
    segs = [(min(p[0], q[0]) - 2, min(p[1], q[1]), max(p[0], q[0]) + 2, max(p[1], q[1]))
            for ln in lay["lines"] for p, q in zip(ln["pts"], ln["pts"][1:], strict=False)]
    placed = []
    for ln in lay["lines"]:
        ln.pop("lab_clash", None)
        if ln.get("kind") != "link" or not ln.get("label"):
            continue
        w, pts = tw(ln["label"], 13), ln["pts"]
        if len(pts) == 2 and pts[0][0] == pts[1][0]:      # straight vertical
            x, ym = pts[0][0], (pts[0][1] + pts[1][1]) / 2 + 5
            cands = [(x + 6, ym, "start"), (x - 6, ym, "end")]
        elif len(pts) == 2:                                # side by side
            x, y = (pts[0][0] + pts[1][0]) / 2, pts[0][1]
            cands = [(x, y - 6, "middle"), (x, y + 16, "middle")]
        else:                                              # elbow
            (xa, ya), (_, ym), (xb, yb) = pts[0], pts[1], pts[3]
            lowx, lowy = (xb, yb) if yb > ya else (xa, ya)
            vy = (ym + lowy) / 2 + 5
            cands = [(lowx + 6, vy, "start"), (lowx - 6, vy, "end"), ((xa + xb) / 2, ym + 15, "middle"), ((xa + xb) / 2, ym - 5, "middle")]
        own = [(min(p[0], q[0]) - 2, min(p[1], q[1]), max(p[0], q[0]) + 2, max(p[1], q[1])) for p, q in zip(pts, pts[1:], strict=False)]
        def clear(c, w=w, own=own):
            r = _label_box(c[0], c[1], c[2], w)
            return (r[0] >= 112 and r[2] <= W - 12 and not any(_boxes_hit(r, q) for q in solid + placed)
                    and not any(_boxes_hit(r, q) for q in segs if q not in own))
        pick = next((c for c in cands if clear(c)), None)
        if pick is None:
            pick, ln["lab_clash"] = cands[0], True
        ln["lab"] = pick
        placed.append(_label_box(pick[0], pick[1], pick[2], w))


# ---------- checks ----------
def check_spec(spec):
    errs = []
    ids = [s["id"] for s in spec.get("stages", [])]
    if not 2 <= len(ids) <= 7:
        errs.append("use 2 to 7 stages in the system layout")
    known = set(ids) | {t["id"] for t in spec.get("top", [])} | {f["id"] for f in spec.get("files", [])}
    for grp in ("top", "files"):
        for t in spec.get(grp, []):
            sp = t.get("span", [ids[0], ids[0]] if ids else [])
            if len(sp) != 2 or any(s not in ids for s in sp) or (ids and ids.index(sp[0]) > ids.index(sp[1])):
                errs.append(f"{t['id']}: span must name two stages, left to right")
    for st in spec.get("stages", []):
        if len(st.get("items", [])) > 6:
            errs.append(f"{st['id']}: at most 6 items in a stage")
        for it in st.get("items", []):
            if it.get("kind", "skill") not in KIND:
                errs.append(f"{st['id']}: item {it['label']!r} has unknown kind {it.get('kind')!r} (use {', '.join(KIND)})")
            if it.get("status") and it["status"] not in STATUS:
                errs.append(f"{st['id']}: item {it['label']!r} has unknown status {it['status']!r}")
    for lk in spec.get("links", []):
        if lk.get("from") not in known or lk.get("to") not in known:
            errs.append(f"link {lk.get('from')}->{lk.get('to')}: unknown box")
    return errs


def _seg_hits_box(p, q, e, pad=1):
    (x1, y1), (x2, y2) = p, q
    lo_x, hi_x, lo_y, hi_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    return lo_x < e["x"] + e["w"] - pad and hi_x > e["x"] + pad and lo_y < e["y"] + e["h"] - pad and hi_y > e["y"] + pad


def check(spec, lay):
    errs, warns = [], []
    cw = lay["cw"]
    for e in lay["els"].values():
        lab = e["label"]
        if not lab[:1].isupper() and not re.match(r"^[\w.-]+\.\w+$", lab.split()[0]):
            errs.append(f"{e['id']}: title should start with a capital: {lab!r}")
        if not (ad.ICONS / f"{e.get('icon', 'circle')}.svg").exists():
            errs.append(f"{e['id']}: no icon named {e.get('icon')!r}")
        if e["type"] == "stage":
            room = cw - 48
            if tw(lab, 19, True) > room:
                errs.append(f"{e['id']}: stage name too wide: {lab!r}")
            for it in e.get("items", []):
                r = cw - 16 - 30 - (pill_w(STATUS[it["status"]][0], True) + 8 if it.get("status") else 8)
                if tw(it["label"], 13.5) > r:
                    errs.append(f"{e['id']}: item too wide for its row: {it['label']!r}")
                if len(it["label"].split()) > 4:
                    warns.append(f"{e['id']}: item over 4 words: {it['label']!r}")
                if not (ad.ICONS / f"{it.get('icon', 'circle')}.svg").exists():
                    errs.append(f"{e['id']}: no icon named {it.get('icon')!r}")
            if e.get("get") and tw("You get: " + e["get"], 13.5) > cw - 20:
                errs.append(f"{e['id']}: 'You get' line too wide: {e['get']!r}")
            if e.get("loop") and pill_w("↻ " + e["loop"], True) > cw - 20:
                errs.append(f"{e['id']}: loop note too wide: {e['loop']!r}")
            if badge_zone(e) and badge_zone(e)[0] < e["x"] + 4:
                errs.append(f"{e['id']}: too many step badges for the box width")
        else:
            pw = pill_w(STATUS[e["status"]][0], False) + 12 if e.get("status") else 0
            if tw(lab, 16.5, True) > e["w"] - 46 - pw:
                errs.append(f"{e['id']}: title too wide for its box: {lab!r}")
            if tw(e.get("sub", ""), 13.5) > e["w"] - 28:
                errs.append(f"{e['id']}: subline too wide for its box: {e.get('sub')!r}")
    for nd in lay["needs"]:
        pw = pill_w(STATUS[nd["status"]][0], True) + 14 if nd.get("status") else 0
        lines = nd.get("lines", [nd.get("note", "")])
        if tw(nd["label"], 15, True) > nd["w"] - 44 - pw or any(tw(t, 13) > nd["w"] - 26 for t in lines):
            errs.append(f"card {nd['label']!r}: text too wide for its box")
        if len(lines) > 2:
            errs.append(f"card {nd['label']!r}: at most 2 lines")
        if nd.get("kind") and nd["kind"] not in CARD_KIND:
            errs.append(f"card {nd['label']!r}: unknown kind {nd['kind']!r}")
        if nd.get("status") and nd["status"] not in STATUS:
            errs.append(f"card {nd['label']!r}: unknown status {nd['status']!r}")
    # arrows: never through a box that isn't an end; labels must have room; count crossings
    for ln in lay["lines"]:
        ends = ln.get("ends", ())
        for p, q in zip(ln["pts"], ln["pts"][1:], strict=False):
            for e in lay["els"].values():
                if e["id"] not in ends and _seg_hits_box(p, q, e, pad=0.5) and ln.get("kind") != "flow":
                    errs.append(f"arrow {'->'.join(ends)} runs through {e['id']}")
        if ln.get("lab_clash"):
            errs.append(f"arrow {'->'.join(ends)}: no clear spot for label {ln['label']!r}; shorten it or move a box")
    segs = [(ln, p, q) for ln in lay["lines"] for p, q in zip(ln["pts"], ln["pts"][1:], strict=False)]
    crossings = 0
    for i, (la, a1, a2) in enumerate(segs):
        for lb, b1, b2 in segs[i + 1:]:
            if la is lb:
                continue
            ha, hb = a1[1] == a2[1], b1[1] == b2[1]
            if ha == hb:
                continue
            h1, h2, v1, v2 = (a1, a2, b1, b2) if ha else (b1, b2, a1, a2)
            if min(h1[0], h2[0]) < v1[0] < max(h1[0], h2[0]) and min(v1[1], v2[1]) < h1[1] < max(v1[1], v2[1]):
                crossings += 1
    if crossings:
        warns.append(f"{crossings} arrow crossing(s); move a box's span or drop a link")
    if not spec.get("title", "")[:1].isupper():
        errs.append("title should start with a capital")
    if spec.get("steps") and len(spec["steps"]) > 12:
        errs.append("at most 12 steps in the side list")
    return errs, warns


# ---------- HTML ----------
def _icon_inner(name):
    t = re.sub(r"<!--.*?-->", "", (ad.ICONS / f"{name}.svg").read_text(encoding="utf-8"))
    return re.search(r"<svg[^>]*>(.*)</svg>", t, re.S).group(1)


def _svg_icon(name, color, x, y, s):
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({s / 24:.4f})" fill="none" stroke="#{color}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round">{_icon_inner(name)}</g>')


def _pill_svg(x_right, y, status, small=False, text=None):
    if text is None:
        t, f, c, b = STATUS[status]
    else:
        t, f, c, b = text, "FFF4E8", C["orange"], C["orange"]
    h = 17 if small else 21
    w = pill_w(t, small)
    dash = ' stroke-dasharray="3 2"' if status == "later" else ""
    return (f'<rect x="{x_right - w:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="#{f}" stroke="#{b}"{dash}/>'
            f'<text x="{x_right - w / 2:.1f}" y="{y + h - (4.5 if small else 6):.1f}" text-anchor="middle" class="{"pls" if small else "pl"}" fill="#{c}">{html.escape(t)}</text>')


def _badges(e):
    st = e.get("steps", [])
    out = []
    for i, n in enumerate(st):
        cx = e["x"] + e["w"] - 14 - (len(st) - 1 - i) * 22
        out.append(f'<circle cx="{cx:.1f}" cy="{e["y"]}" r="10" fill="#{C["navy"]}" stroke="#fff" stroke-width="2"/>'
                   f'<text x="{cx:.1f}" y="{e["y"] + 4.5}" text-anchor="middle" class="bn">{n}</text>')
    return "".join(out)


def ds(xs):
    return " ".join(map(str, xs))


def build_svg(spec, lay):
    cw = lay["cw"]
    s = [f'<svg id="dg" viewBox="0 0 {W} {lay["H"]}" width="{W}" height="{lay["H"]}" xmlns="http://www.w3.org/2000/svg"><defs>']
    for col in sorted({ln["color"] for ln in lay["lines"]}):
        s.append(f'<marker id="m{col}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#{col}"/></marker>')
    s.append("</defs>")
    for b in lay["bands"]:
        s.append(f'<rect x="{BAND_X}" y="{b["y"]}" width="{W - 2 * BAND_X}" height="{b["h"]}" rx="12" fill="#{b["bg"]}"/>')
        l1, *l2 = b["label"]
        mid = b["y"] + b["h"] / 2
        s.append(f'<text x="{LABEL_X}" y="{mid - (6 if l2 else -6)}" class="bl" fill="#{b["color"]}">{html.escape(l1)}</text>')
        if l2:
            s.append(f'<text x="{LABEL_X}" y="{mid + 14}" class="bl2" fill="#{b["color"]}">{html.escape(l2[0])}</text>')
    for ln in lay["lines"]:
        p = " ".join(f"{a:.1f},{b:.1f}" for a, b in ln["pts"])
        dash = ' stroke-dasharray="6 4"' if ln.get("dash") else ""
        lab = ""
        if ln.get("label") and ln.get("lab"):
            x, y, anc = ln["lab"]
            col = ln["color"] if ln["color"] != C["navy"] else C["muted"]
            lab = f'<text x="{x:.1f}" y="{y:.1f}" class="al" text-anchor="{anc}" fill="#{col}">{html.escape(ln["label"])}</text>'
        s.append(f'<g class="w" data-s="{ds(ln["steps"])}"><polyline points="{p}" fill="none" stroke="#{ln["color"]}" stroke-width="2" '
                 f'stroke-linejoin="round"{dash} marker-end="url(#m{ln["color"]})"/>{lab}</g>')
    for e in lay["els"].values():
        g = [f'<g class="b" data-s="{ds(e.get("steps", []))}" data-id="{e["id"]}">']
        if e["type"] == "stage":
            x, y = e["x"], e["y"]
            g.append(f'<rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{e["h"]}" rx="10" fill="#{C["lightblue"]}" stroke="#{C["blue"]}" stroke-width="1.8"/>')
            g.append(_svg_icon(e.get("icon", "circle"), C["blue"], x + 10, y + 11, 22))
            g.append(f'<text x="{x + 38:.1f}" y="{y + 29}" class="nmb" fill="#{C["navy"]}">{html.escape(e["label"])}</text>')
            items = e.get("items", [])
            for j, it in enumerate(items):
                cy = y + 44 + j * ITEM_STEP
                f, bd, ic, dashed = KIND[it.get("kind", "skill")]
                dash = ' stroke-dasharray="4 3"' if dashed or it.get("status") == "later" else ""
                g.append(f'<g class="it" data-tip="{html.escape(json.dumps(it))}"><rect x="{x + 8:.1f}" y="{cy}" width="{cw - 16:.1f}" height="{ITEM_H}" rx="6" fill="#{f}" stroke="#{bd}" stroke-width="1.1"{dash}/>')
                g.append(_svg_icon(it.get("icon", "circle"), ic, x + 14, cy + 5, 16))
                g.append(f'<text x="{x + 36:.1f}" y="{cy + 17.5}" class="cn" fill="#{C["ink"]}">{html.escape(it["label"])}</text>')
                if it.get("status"):
                    g.append(_pill_svg(x + cw - 12, cy + 4.5, it["status"], small=True))
                g.append("</g>")
            if e.get("loop"):
                g.append(_pill_svg(x + cw - 10, y + 44 + len(items) * ITEM_STEP + 4, None, small=True, text="↻ " + e["loop"]))
            if e.get("get"):
                g.append(f'<line x1="{x + 10:.1f}" y1="{y + e["h"] - 36}" x2="{x + cw - 10:.1f}" y2="{y + e["h"] - 36}" stroke="#C9D6EA"/>')
                g.append(f'<text x="{x + 12:.1f}" y="{y + e["h"] - 13}" class="yg"><tspan fill="#{C["navy"]}" font-weight="700">You get: </tspan>'
                         f'<tspan fill="#{C["ink"]}">{html.escape(e["get"])}</tspan></text>')
        else:
            line = PURPLE if e["type"] == "file" else (C["navy"] if e.get("kind", "you") == "you" else C["muted"])
            g.append(f'<rect x="{e["x"]:.1f}" y="{e["y"]}" width="{e["w"]:.1f}" height="{e["h"]}" rx="10" fill="#fff" stroke="#{line}" stroke-width="1.4"/>')
            g.append(_svg_icon(e.get("icon", "circle"), line, e["x"] + 12, e["y"] + 13, 20))
            g.append(f'<text x="{e["x"] + 40:.1f}" y="{e["y"] + 29}" class="nm" fill="#{C["navy"]}">{html.escape(e["label"])}</text>')
            g.append(f'<text x="{e["x"] + 14:.1f}" y="{e["y"] + e["h"] - 22}" class="sm" fill="#{C["muted"]}">{html.escape(e.get("sub", ""))}</text>')
            if e.get("status"):
                g.append(_pill_svg(e["x"] + e["w"] - 10, e["y"] + 13, e["status"]))
        g.append(_badges(e) + "</g>")
        s.append("".join(g))
    for nd in lay["needs"]:
        s.append(_card_svg(nd))
    s.append("</svg>")
    return "".join(s)


def _card_look(nd):
    if nd.get("kind"):
        f, bd, ic, dashed = CARD_KIND[nd["kind"]]
        return f, bd, ic, dashed
    col = STATUS[nd["status"]][3]
    return "FFFFFF", col, col, False


def _card_svg(nd):
    f, bd, ic, dashed = _card_look(nd)
    x, y = nd["x"], nd["y"]
    dash = ' stroke-dasharray="5 3"' if dashed else ""
    out = [f'<g class="b" data-s="{ds(nd.get("steps", []))}" data-id="{nd["id"]}"><rect x="{x:.1f}" y="{y}" width="{nd["w"]:.1f}" height="{nd["h"]}" rx="10" fill="#{f}" stroke="#{bd}" stroke-width="1.6"{dash}/>',
           _svg_icon(nd.get("icon", "circle"), ic, x + 12, y + 14, 20),
           f'<text x="{x + 40:.1f}" y="{y + 30}" class="nm2" fill="#{C["navy"]}">{html.escape(nd["label"])}</text>']
    if nd.get("status"):
        out.append(_pill_svg(x + nd["w"] - 10, y + 15, nd["status"], small=True))
    for i, t in enumerate(nd.get("lines", [nd.get("note", "")])):
        out.append(f'<text x="{x + 14:.1f}" y="{y + 54 + i * 17}" class="sm3" fill="#{C["muted"]}">{html.escape(t)}</text>')
    out.append(_badges(nd) + "</g>")
    return "".join(out)


def legend_items(spec):
    used = {it.get("kind", "skill") for st in spec["stages"] for it in st.get("items", [])}
    names = spec.get("legend", {})
    return [(k, names.get(k, KIND_LEGEND[k])) for k in KIND if k in used]


def render_html(spec, lay, out):
    steps = spec.get("steps", [])
    def li(i, st):
        ico = f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#{C["navy"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_icon_inner(st.get("icon", "circle"))}</svg>'
        return f'<li data-s="{i}"><span class="n">{i}</span>{ico}<div><b>{html.escape(st["label"])}</b><span>{html.escape(st.get("text", ""))}</span></div></li>'
    steps_html = "".join(li(i + 1, st) for i, st in enumerate(steps))
    leg = "".join(f'<span><i style="background:#{KIND[k][0]};border:1.5px {"dashed" if KIND[k][3] else "solid"} #{KIND[k][1]}"></i>{t}</span>' for k, t in legend_items(spec))
    if any(st.get("loop") for st in spec["stages"]):
        leg += f'<span style="color:#{C["orange"]};font-weight:700">↻ repeats</span>'
    if any(ln.get("dash") for ln in lay["lines"]):
        leg += f'<span style="color:#{C["orange"]};font-weight:700">- - - loops back</span>'
    details = {e["id"]: {"name": e["label"], "detail": e.get("detail", ""), "steps": e.get("steps", []), "status": e.get("status")}
               for e in list(lay["els"].values()) + lay["needs"]}
    step_txt = {i + 1: [st["label"], st.get("detail", st.get("text", ""))] for i, st in enumerate(steps)}
    font_reg, font_bold = Path(ad.font_file(False)).resolve().as_uri(), Path(ad.font_file(True)).resolve().as_uri()
    page = PAGE
    for k, v in {"TITLE": html.escape(spec["title"]), "SENTENCE": html.escape(spec.get("sentence", "")), "FONTREG": font_reg, "FONTBOLD": font_bold,
                 "FONT": C["font"], "SIDE": str(SIDE_W), "W": str(W), "STEPS": steps_html, "LEGEND": leg, "D": json.dumps(details),
                 "STEP": json.dumps(step_txt), "LEGTITLE": html.escape(spec.get("legend_title", "Inside a stage:")), "SW": json.dumps(STATUS_WORDS)}.items():
        page = page.replace("%" + k + "%", v)
    for k, v in C.items():
        page = page.replace("%" + k + "%", v)
    page = page.replace("%orangeC%", C["orange"]).replace("%SVG%", build_svg(spec, lay))
    out.write_text(page, encoding="utf-8")


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%TITLE%</title>
<style>
@font-face{font-family:AD;src:url("%FONTREG%");font-weight:400}
@font-face{font-family:AD;src:url("%FONTBOLD%");font-weight:700}
body{margin:0;background:#fff;color:#%ink%;font-family:AD,"%FONT%","Segoe UI",sans-serif}
.wrap{width:calc(%W%px + %SIDE%px + 20px);margin:0 auto;padding:24px 20px}
h1{margin:0;color:#%navy%;font-size:30px} .sub{color:#%muted%;font-size:16px;margin:6px 0 14px}
.row{display:flex;gap:20px;align-items:flex-start}
.bl{font-size:16px;font-weight:700} .bl2{font-size:13.5px;font-weight:700}
.nm{font-size:16.5px;font-weight:700} .nm2{font-size:15px;font-weight:700} .nmb{font-size:19px;font-weight:700}
.cn,.sm,.yg{font-size:13.5px} .sm3{font-size:13px} .al{font-size:13px}
.pl{font-size:12.5px;font-weight:700} .pls{font-size:10.5px;font-weight:700} .bn{font-size:12.5px;font-weight:700;fill:#fff}
.b{cursor:pointer} .b:hover>rect:first-child{stroke-width:3}
svg .w,svg .b{transition:opacity .2s} .dim .w:not(.lit),.dim .b:not(.lit){opacity:.12}
.legend{display:flex;gap:16px;font-size:14px;margin:8px 4px 0;align-items:center;flex-wrap:wrap} .legend b{color:#%navy%}
.legend i{display:inline-block;width:14px;height:14px;border-radius:4px;margin-right:6px;vertical-align:-2px;box-sizing:border-box}
.side{width:%SIDE%px;flex:none}
.side h2{font-size:14px;color:#%navy%;margin:4px 0 8px;text-transform:uppercase;letter-spacing:.06em}
.side ol{list-style:none;margin:0;padding:0}
.side li{display:flex;gap:8px;align-items:flex-start;padding:5px 7px;border-radius:8px;cursor:pointer;margin-bottom:1px}
.side li:hover{background:#%lightblue%} .side li.on{background:#%navy%} .side li.on b,.side li.on span{color:#fff} .side li.on svg *{stroke:#fff}
.side li .n{flex:none;width:21px;height:21px;border-radius:50%;background:#%navy%;color:#fff;font-weight:700;font-size:12.5px;display:flex;align-items:center;justify-content:center}
.side li.on .n{background:#fff;color:#%navy%} .side li svg{flex:none;margin-top:2px}
.side li b{display:block;font-size:14.5px;color:#%navy%} .side li span{font-size:13px;color:#%muted%;line-height:1.3}
.detail{margin-top:10px;border:1px solid #E1E6EE;border-radius:10px;padding:11px 13px;font-size:14px;line-height:1.45;min-height:110px}
.detail h3{margin:0 0 4px;color:#%navy%;font-size:15.5px}
.static .detail{display:none}
</style></head><body><div class="wrap">
<h1>%TITLE%</h1><div class="sub">%SENTENCE%</div>
<div class="row"><div style="width:%W%px">%SVG%<div class="legend"><b>%LEGTITLE%</b>%LEGEND%</div></div>
<div class="side"><h2>The run, step by step</h2><ol id="steps">%STEPS%</ol>
<div class="detail" id="detail"><h3>Click a step or a box</h3>Each step lights up the parts it uses.</div></div></div></div>
<script>
if(location.search.includes('static')) document.body.classList.add('static');
const D=%D%, STEP=%STEP%, SW=%SW%;
const dg=document.getElementById('dg'), det=document.getElementById('detail'); let cur=null;
const esc=s=>String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;');
function light(n){document.querySelectorAll('#steps li').forEach(l=>l.classList.toggle('on',+l.dataset.s===n));
 dg.classList.toggle('dim',n!==null);
 dg.querySelectorAll('[data-s]').forEach(e=>e.classList.toggle('lit',n!==null&&e.dataset.s.split(' ').map(Number).includes(n)));}
document.querySelectorAll('#steps li').forEach(l=>l.onclick=()=>{const n=+l.dataset.s;cur=(cur===n)?null:n;light(cur);
 det.innerHTML=cur?('<h3>'+n+'. '+esc(STEP[n][0])+'</h3>'+esc(STEP[n][1])):'<h3>Click a step or a box</h3>Each step lights up the parts it uses.';});
dg.querySelectorAll('.b').forEach(b=>b.onclick=ev=>{const it=ev.target.closest('.it');
 if(it){const d=JSON.parse(it.dataset.tip);det.innerHTML='<h3>'+esc(d.label)+'</h3>'+esc(d.detail||'')+(d.status?'<div style="margin-top:6px"><b style="color:#%orangeC%">'+SW[d.status]+'</b></div>':'');return;}
 const d=D[b.dataset.id];
 det.innerHTML='<h3>'+esc(d.name)+'</h3>'+esc(d.detail)+'<div style="margin-top:6px;color:#%muted%">'+(d.steps.length?'Steps '+d.steps.join(', '):'')+(d.status?' · <b>'+SW[d.status]+'</b>':'')+'</div>';});
if(location.hash.startsWith('#step=')){cur=+location.hash.slice(6);light(cur);}
</script></body></html>"""


# ---------- PNG ----------
def render_png(html_path, out, lay):
    url = html_path.resolve().as_uri() + "?static"
    profile = Path(tempfile.gettempdir()) / "archdiag-browser"
    width = W + SIDE_W + 20 + 40
    height = 24 + 90 + max(lay["H"] + 40, 60 + 64 * 9) + 30
    subprocess.run([ad.find_browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",  # noqa: S603
                    "--force-device-scale-factor=2", f"--window-size={width},{height}", "--virtual-time-budget=4000",
                    f"--screenshot={out}", url], check=True, capture_output=True, timeout=120)


# ---------- PPTX: 1 px = 1 pt, so text keeps its size ----------
def render_pptx(spec, lay, out, render=True):
    from lxml import etree
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Pt

    OY = 78                                   # diagram top offset (title above)
    side_x = W + 24
    steps = spec.get("steps", [])
    total_h = OY + max(lay["H"] + 34, 40 + 52 * len(steps)) + 10
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(side_x + SIDE_W + 16), Pt(total_h)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rgb = RGBColor.from_string

    def rect(x, y, w, h, fill=None, line=None, dash=False, r=10, width=1.4, oval=False):
        shp = s.shapes.add_shape(MSO_SHAPE.OVAL if oval else MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
        if not oval:
            shp.adjustments[0] = min(0.5, r / max(1, min(w, h)))
        if fill:
            shp.fill.solid()
            shp.fill.fore_color.rgb = rgb(fill)
        else:
            shp.fill.background()
        if line:
            shp.line.color.rgb = rgb(line)
            shp.line.width = Pt(width)
            if dash:
                shp.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        return shp

    def text(x, base, t, size, color, bold=False, anchor="start", runs=None):
        w = (sum(tw(r[0], size, r[2]) for r in runs) if runs else tw(t, size, bold)) + 6
        left = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
        tb = s.shapes.add_textbox(Pt(left - (3 if anchor == "start" else 0)), Pt(base - size * 1.0), Pt(w), Pt(size * 1.3))
        tf = tb.text_frame
        tf.word_wrap = False
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.TOP
        par = tf.paragraphs[0]
        par.alignment = {"start": PP_ALIGN.LEFT, "middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}[anchor]
        for rt, rc, rb in (runs or [(t, color, bold)]):
            r = par.add_run()
            r.text = rt
            r.font.size, r.font.bold, r.font.name = Pt(size), rb, C["font"]
            r.font.color.rgb = rgb(rc)
        return tb

    def seg(p, q, color, dash=False, head=False, width=2):
        c = s.shapes.add_connector(1, Pt(p[0]), Pt(p[1] + OY), Pt(q[0]), Pt(q[1] + OY))
        c.line.color.rgb = rgb(color)
        c.line.width = Pt(width)
        if dash:
            c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        if head:
            e = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))  # noqa: SLF001 - python-pptx has no API for arrowheads
            e.set("type", "triangle")
            e.set("w", "med")
            e.set("len", "med")

    def pic(name, color, x, y, size):
        s.shapes.add_picture(ad.icon_png(name, color), Pt(x), Pt(y + OY), Pt(size), Pt(size))

    def pill(x_right, y, status, small=False, label=None):
        t, f, c, b = (label, "FFF4E8", C["orange"], C["orange"]) if label else STATUS[status]
        h = 17 if small else 21
        w = pill_w(t, small)
        rect(x_right - w, y + OY, w, h, f, b, dash=status == "later", r=h / 2, width=1)
        text(x_right - w / 2, y + OY + h - (4.5 if small else 6), t, 10.5 if small else 12.5, c, True, "middle")

    def badges(e):
        st = e.get("steps", [])
        for i, n in enumerate(st):
            cx = e["x"] + e["w"] - 14 - (len(st) - 1 - i) * 22
            rect(cx - 10, e["y"] + OY - 10, 20, 20, C["navy"], "FFFFFF", oval=True, width=2)
            text(cx, e["y"] + OY + 4.5, str(n), 12.5, "FFFFFF", True, "middle")

    text(24, 40, spec["title"], 30, C["navy"], True)
    if spec.get("sentence"):
        text(24, 66, spec["sentence"], 16, C["muted"])
    for b in lay["bands"]:
        rect(BAND_X, b["y"] + OY, W - 2 * BAND_X, b["h"], b["bg"], r=12)
        l1, *l2 = b["label"]
        mid = b["y"] + b["h"] / 2 + OY
        text(LABEL_X, mid - (6 if l2 else -6), l1, 16, b["color"], True)
        if l2:
            text(LABEL_X, mid + 14, l2[0], 13.5, b["color"], True)
    for ln in lay["lines"]:
        pts = ln["pts"]
        for i in range(len(pts) - 1):
            seg(pts[i], pts[i + 1], ln["color"], ln.get("dash", False), head=i == len(pts) - 2)
        if ln.get("label") and ln.get("lab"):
            x, y, anc = ln["lab"]
            text(x, y + OY, ln["label"], 13, ln["color"] if ln["color"] != C["navy"] else C["muted"], anchor=anc)
    cw = lay["cw"]
    for e in lay["els"].values():
        if e["type"] == "stage":
            x, y = e["x"], e["y"]
            rect(x, y + OY, cw, e["h"], C["lightblue"], C["blue"], width=1.8)
            pic(e.get("icon", "circle"), C["blue"], x + 10, y + 11, 22)
            text(x + 38, y + OY + 29, e["label"], 19, C["navy"], True)
            items = e.get("items", [])
            for j, it in enumerate(items):
                cy = y + 44 + j * ITEM_STEP
                f, bd, ic, dashed = KIND[it.get("kind", "skill")]
                rect(x + 8, cy + OY, cw - 16, ITEM_H, f, bd, dash=dashed or it.get("status") == "later", r=6, width=1.1)
                pic(it.get("icon", "circle"), ic, x + 14, cy + 5, 16)
                text(x + 36, cy + OY + 17.5, it["label"], 13.5, C["ink"])
                if it.get("status"):
                    pill(x + cw - 12, cy + 4.5, it["status"], small=True)
            if e.get("loop"):
                pill(x + cw - 10, y + 44 + len(items) * ITEM_STEP + 4, None, small=True, label="↻ " + e["loop"])
            if e.get("get"):
                seg((x + 10, y + e["h"] - 36), (x + cw - 10, y + e["h"] - 36), "C9D6EA", width=1)
                text(x + 12, y + OY + e["h"] - 13, "", 13.5, C["ink"], runs=[("You get: ", C["navy"], True), (e["get"], C["ink"], False)])
        else:
            line = PURPLE if e["type"] == "file" else (C["navy"] if e.get("kind", "you") == "you" else C["muted"])
            rect(e["x"], e["y"] + OY, e["w"], e["h"], "FFFFFF", line)
            pic(e.get("icon", "circle"), line, e["x"] + 12, e["y"] + 13, 20)
            text(e["x"] + 40, e["y"] + OY + 29, e["label"], 16.5, C["navy"], True)
            text(e["x"] + 14, e["y"] + OY + e["h"] - 22, e.get("sub", ""), 13.5, C["muted"])
            if e.get("status"):
                pill(e["x"] + e["w"] - 10, e["y"] + 13, e["status"])
        badges(e)
    for nd in lay["needs"]:
        f, bd, ic, dashed = _card_look(nd)
        rect(nd["x"], nd["y"] + OY, nd["w"], nd["h"], f, bd, dash=dashed, width=1.6)
        pic(nd.get("icon", "circle"), ic, nd["x"] + 12, nd["y"] + 14, 20)
        text(nd["x"] + 40, nd["y"] + OY + 30, nd["label"], 15, C["navy"], True)
        if nd.get("status"):
            pill(nd["x"] + nd["w"] - 10, nd["y"] + 15, nd["status"], small=True)
        for i, t in enumerate(nd.get("lines", [nd.get("note", "")])):
            text(nd["x"] + 14, nd["y"] + OY + 54 + i * 17, t, 13, C["muted"])
        badges(nd)
    # legend
    lx, ly = 14, OY + lay["H"] + 20
    lt = spec.get("legend_title", "Inside a stage:")
    text(lx, ly, lt, 14, C["navy"], True)
    lx += tw(lt, 14, True) + 14
    for k, t in legend_items(spec):
        f, bd, _, dashed = KIND[k]
        rect(lx, ly - 12, 14, 14, f, bd, dash=dashed, r=3, width=1.5)
        text(lx + 20, ly, t, 14, C["ink"])
        lx += 20 + tw(t, 14) + 16
    if any(st.get("loop") for st in spec["stages"]):
        text(lx, ly, "↻ repeats", 14, C["orange"], True)
    # step list
    text(side_x, OY + 6, "THE RUN, STEP BY STEP", 14, C["navy"], True)
    yy = OY + 26
    for i, st in enumerate(steps):
        rect(side_x, yy, 21, 21, C["navy"], oval=True)
        text(side_x + 10.5, yy + 15.5, str(i + 1), 12.5, "FFFFFF", True, "middle")
        s.shapes.add_picture(ad.icon_png(st.get("icon", "circle"), C["navy"]), Pt(side_x + 28), Pt(yy + 2), Pt(17), Pt(17))
        text(side_x + 52, yy + 15, st["label"], 14.5, C["navy"], True)
        lines = _wrap_px(st.get("text", ""), 13, SIDE_W - 56)
        for k, ln in enumerate(lines[:2]):
            text(side_x + 52, yy + 33 + k * 17, ln, 13, C["muted"])
        yy += 26 + 17 * min(2, len(lines)) + 10
    prs.save(out)
    if render:
        import os
        if os.name == "nt":
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",  # noqa: S603, S607
                            str(ad.SKILL / "bin" / "render_pptx.ps1"), "-File", str(out),
                            "-OutDir", str(out.parent / f"{out.stem}-renders")], check=True, capture_output=True, timeout=180)


def _wrap_px(t, px, width):
    lines, cur = [], ""
    for w in t.split():
        trial = (cur + " " + w).strip()
        if cur and tw(trial, px) > width:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines
