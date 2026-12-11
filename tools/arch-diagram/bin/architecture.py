"""The "architecture" layout: the parts of a system as nodes, grouped by where they run, with the story on the arrows.

Placement is by hand: the spec gives each container and node a position, and nodes size themselves to their
text unless a size is given. Arrows are right-angle paths through given points. Step numbers ride on the
arrows, and arrow labels find a clear spot next to them unless placed. The checker catches what hand
placement gets wrong: overlaps, arrows through parts, labels that collide, text that doesn't fit.
"""
import html
import json
import subprocess  # noqa: S404 - runs a local browser and PowerPoint to render our own files
import tempfile
from pathlib import Path

import archdiag as ad
import system as sy

C = ad.C
PAL = {"navy": C["navy"], "blue": C["blue"], "teal": C["teal"], "purple": sy.PURPLE, "grey": "8A9493",
       "muted": C["muted"], "orange": C["orange"], "red": C["red"], "ink": C["ink"]}
BG = {"navy": "F6F7F9", "blue": "F2F7FD", "teal": "F3FAF8", "purple": "F7F5FC", "grey": "F7F8F8",
      "muted": "F7F8F8", "orange": "FFF6EC", "red": "FCF1F1", "ink": "F7F8F8"}
TINT = {"navy": "F4F6FA", "blue": "F4F8FC", "teal": C["mint"], "purple": "F7F5FC", "grey": "F7F8F8",
        "muted": "F7F8F8", "orange": "FFF4E8", "red": "FCF1F1", "ink": "F7F8F8"}
SHAPES = ("tile", "circle", "chat", "window", "docs", "store")
NM, NMB, SM, AL, TAG, TAG2 = 15.5, 17, 13, 14, 16, 14      # font px: name, big name, small, arrow label, tags
LINE = 17                                                   # arrow-label line height
BADGE_R, BADGE_GAP = 11.5, 25
SIDE_W = sy.SIDE_W


def tw(t, px, bold=False):
    return sy.tw(t, px, bold)


def col(name):
    return PAL.get(name, name)


# ---------- geometry ----------
def _subs(n):
    s = n.get("sub", [])
    return [s] if isinstance(s, str) else s


def _need(n):
    """The width and height a node needs for its text."""
    shape, subs, st = n.get("shape", "tile"), _subs(n), n.get("status")
    pw = sy.pill_w(sy.STATUS[st][0], True) if st else 0
    sw = max((tw(t, SM) for t in subs), default=0)
    if shape == "tile":
        isz = 34 if n.get("big") else 28
        w = max(tw(n["label"], NMB if n.get("big") else NM, True), sw, pw + 2) + 28
        h = isz + (50 + 16 * (len(subs) - 1) + 14 if subs else 46)
    elif shape == "circle":
        r = n.get("r", 30)
        w = max(2 * r, tw(n["label"], NM, True), sw) + 4
        h = 2 * r + 28 + 18 * len(subs)
    elif shape == "chat":
        w = max(tw(n["label"], NM, True) + 46, sw + 28, pw + 30)
        h = 85
    elif shape == "window":
        w = max(tw(n["label"], NM, True) + 50, sw + 28, pw + 30, 200)
        h = 150
    elif shape == "docs":
        w = max(tw(n["label"], NM, True), sw) + 36
        h = 70 + 16 * len(subs) + 8
    else:  # store
        w = max(tw(n["label"], NM, True) + 54, sw + 32, pw + 30)
        h = 72 + 17 * len(subs) + 18
    return w, h


def node_geom(n):
    nw, nh = _need(n)
    g = {"id": n["id"], "x": n["x"], "y": n["y"], "w": n.get("w", nw), "h": n.get("h", nh), "need": (nw, nh)}
    if n.get("shape") == "circle":                       # the circle's own box sits centred at the top
        r = n.get("r", 30)
        g["cx"], g["r"] = g["x"] + g["w"] / 2, r
    if n.get("shape") == "docs":                          # the stack behind adds 12 px down and right
        g["hit"] = (g["x"], g["y"], g["w"] + 12, g["h"] + 12)
    else:
        g["hit"] = (g["x"], g["y"], g["w"] + (5 if n.get("shape") in ("tile", "window") else 0),
                    g["h"] + (5 if n.get("shape") in ("tile", "window") else 0))
    st = n.get("status")
    if st:
        pw = sy.pill_w(sy.STATUS[st][0], True)
        if n.get("shape") == "circle":
            px = g["cx"] + g["r"] + 4
            g["pill"] = (px, g["y"] + 4, pw, 17)
        else:
            g["pill"] = (g["x"] + g["w"] - 8 - pw, g["y"] - 9, pw, 17)
    return g


def tag_box(gr):
    small = gr.get("small", False)
    w = tw(gr["label"], TAG2 if small else TAG, True) + 22
    ty = gr["y"] + gr["h"] if gr.get("tag") == "bottom" else gr["y"]
    tx = gr["x"] + gr.get("tag_x", 14)
    box = (tx, ty - 15, w, 30)
    pill = None
    if gr.get("status"):
        pw = sy.pill_w(sy.STATUS[gr["status"]][0], True)
        pill = (tx + w + 8, ty - 8, pw, 17)
    return box, pill


def _seg_dir(p, q):
    return "h" if p[1] == q[1] else "v"


def _badges_at(pts, steps, num=None):
    """Centres for the step numbers: on the given point, else the middle of the longest segment,
    spread along that segment."""
    segs = list(zip(pts, pts[1:], strict=False))
    if num is None:
        p, q = max(segs, key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
        num = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        d = _seg_dir(p, q)
    else:
        d = "h"
        for p, q in segs:
            if min(p[0], q[0]) - 1 <= num[0] <= max(p[0], q[0]) + 1 and min(p[1], q[1]) - 1 <= num[1] <= max(p[1], q[1]) + 1:
                d = _seg_dir(p, q)
                break
    n = len(steps)
    out = []
    for k in range(n):
        off = (k - (n - 1) / 2) * BADGE_GAP
        out.append((num[0] + off, num[1]) if d == "h" else (num[0], num[1] + off))
    return out, num, d


def label_box(x, base, anchor, lines):
    w = max(tw(t, AL) for t in lines)
    left = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
    return (left, base - 12, w, LINE * (len(lines) - 1) + 16)


def _hit(a, b, pad=0):
    return a[0] < b[0] + b[2] + pad and b[0] < a[0] + a[2] + pad and a[1] < b[1] + b[3] + pad and b[1] < a[1] + a[3] + pad


def _seg_hits(p, q, r, pad=0):
    x0, x1 = sorted((p[0], q[0]))
    y0, y1 = sorted((p[1], q[1]))
    return x0 < r[0] + r[2] + pad and r[0] - pad < x1 and y0 < r[1] + r[3] + pad and r[1] - pad < y1


def _touches(pt, r, pad=8):
    return r[0] - pad <= pt[0] <= r[0] + r[2] + pad and r[1] - pad <= pt[1] <= r[1] + r[3] + pad


def face(n, g):
    """The box an arrow should meet: the circle itself, the chat bubble's body, the front page of a stack."""
    if n.get("shape") == "circle":
        return (g["cx"] - g["r"], g["y"], 2 * g["r"], 2 * g["r"])
    if n.get("shape") == "chat":
        return (g["x"], g["y"], g["w"], 70)
    return (g["x"], g["y"], g["w"], g["h"])


def snap(pts, end, box):
    """Move an arrow's end along its own segment onto the facing side of a box."""
    pts = [list(p) for p in pts]
    a, b = (0, 1) if end == "from" else (-1, -2)
    p, q = pts[a], pts[b]
    x, y, w, h = box
    if p[1] == q[1]:                                    # horizontal: meet the left or right side
        p[0] = x + w if q[0] > x + w / 2 else x
    else:                                               # vertical: meet the top or bottom
        p[1] = y + h if q[1] > y + h / 2 else y
    return [tuple(v) for v in pts]


def border_segs(gr):
    x, y, w, h = gr["x"], gr["y"], gr["w"], gr["h"]
    return [((x, y), (x + w, y)), ((x + w, y), (x + w, y + h)), ((x, y + h), (x + w, y + h)), ((x, y), (x, y + h))]


def layout(spec):
    cw, ch = spec.get("canvas", {}).get("w", 1180), spec.get("canvas", {}).get("h", 900)
    nodes = {n["id"]: node_geom(n) for n in spec["nodes"]}
    tags = {}
    for gr in spec.get("groups", []):
        tags[gr["id"]] = tag_box(gr)
    hard = [g["hit"] for g in nodes.values()] + [g["pill"] for g in nodes.values() if "pill" in g]
    hard += [b for b, _ in tags.values()] + [p for _, p in tags.values() if p]
    edges = []
    for i, e in enumerate(spec.get("edges", [])):
        pts = [tuple(p) for p in e["path"]]
        for end in ("from", "to"):
            if e.get(end) in nodes:
                n = next(n for n in spec["nodes"] if n["id"] == e[end])
                pts = snap(pts, end, face(n, nodes[e[end]]))
        steps = e.get("steps", [])
        badges, mid, d = _badges_at(pts, steps, tuple(e["num"]) if e.get("num") else None)
        ends = [nid for nid, g in nodes.items() if _touches(pts[0], g["hit"]) or _touches(pts[-1], g["hit"])]
        ends += [e[k] for k in ("from", "to") if e.get(k) in nodes and e[k] not in ends]
        edges.append({"i": i, "pts": pts, "steps": steps, "badges": badges, "mid": mid, "dir": d, "ends": ends,
                      "color": col(e.get("color", "navy")), "dash": e.get("dash", False), "both": e.get("both", False),
                      "head": e.get("head", True), "label": e.get("label", ""), "spec": e})
    all_segs = [(ed["i"], p, q) for ed in edges for p, q in zip(ed["pts"], ed["pts"][1:], strict=False)]
    all_segs += [(None, p, q) for gr in spec.get("groups", []) for p, q in border_segs(gr)]
    badge_boxes = [(bx - BADGE_R - 2, by - BADGE_R - 2, 2 * BADGE_R + 4, 2 * BADGE_R + 4) for ed in edges for bx, by in ed["badges"]]
    placed, clashes = [], []
    for ed in edges:
        if not ed["label"]:
            ed["lab"] = None
            continue
        lines = ed["label"].split("\n")
        e = ed["spec"]
        if e.get("at"):
            x, y = e["at"]
            ed["lab"] = (x, y, e.get("anchor", "start"), lines)
            placed.append(label_box(x, y, e.get("anchor", "start"), lines))
            continue
        if ed["badges"]:
            xs = [b[0] for b in ed["badges"]]
            ys = [b[1] for b in ed["badges"]]
            bx0, bx1, by0, by1 = min(xs) - BADGE_R, max(xs) + BADGE_R, min(ys) - BADGE_R, max(ys) + BADGE_R
        else:
            bx0 = bx1 = ed["mid"][0]
            by0 = by1 = ed["mid"][1]
        cy = (by0 + by1) / 2
        n = len(lines)
        right = (bx1 + 7, cy + 5 - (n - 1) * LINE / 2, "start")
        left = (bx0 - 7, cy + 5 - (n - 1) * LINE / 2, "end")
        above = (bx0 + (0 if ed["badges"] else -tw(lines[0], AL) / 2), by0 - 7 - (n - 1) * LINE, "start")
        below = (bx0 + (0 if ed["badges"] else -tw(lines[0], AL) / 2), by1 + 15, "start")
        above_r = (bx1 + 6, by0 - 4 - (n - 1) * LINE, "start")
        below_r = (bx1 + 6, by1 + 14, "start")
        cands = [above_r, below_r, right, left, above, below] if ed["dir"] == "h" else [right, left, above, below]
        best = None
        for x, y, anc in cands:
            box = label_box(x, y, anc, lines)
            if box[0] < 4 or box[1] < 4 or box[0] + box[2] > cw - 4 or box[1] + box[3] > ch - 2:
                continue
            if any(_hit(box, r, 2) for r in hard + badge_boxes + placed):
                continue
            crosses = any(_seg_hits(p, q, box, 1) for _, p, q in all_segs)
            if not crosses:
                best = (x, y, anc)
                break
            if best is None:
                best = (x, y, anc)
        if best is None:
            clashes.append(ed["label"].replace("\n", " "))
            best = cands[0]
        ed["lab"] = (*best, lines)
        placed.append(label_box(best[0], best[1], best[2], lines))
    # each node lights up for the steps of the arrows that touch it, unless it names its own
    for n in spec["nodes"]:
        if "steps" in n:
            nodes[n["id"]]["steps"] = n["steps"]
        else:
            nodes[n["id"]]["steps"] = sorted({s for ed in edges if n["id"] in ed["ends"] for s in ed["steps"]})
    return {"W": cw, "H": ch, "nodes": nodes, "tags": tags, "edges": edges, "clashes": clashes}


# ---------- checks ----------
def check_spec(spec):
    errs = []
    for k in ("title", "nodes"):
        if k not in spec:
            errs.append(f"spec needs {k!r}")
    if errs:
        return errs
    ids = [n.get("id") for n in spec["nodes"]] + [g.get("id") for g in spec.get("groups", [])]
    for d in {i for i in ids if ids.count(i) > 1}:
        errs.append(f"id {d!r} is used twice")
    nsteps = len(spec.get("steps", []))
    for n in spec["nodes"]:
        for k in ("id", "label", "x", "y"):
            if k not in n:
                errs.append(f"node {n.get('id', '?')}: needs {k!r}")
        if n.get("shape", "tile") not in SHAPES:
            errs.append(f"node {n.get('id')}: unknown shape {n.get('shape')!r} (use {', '.join(SHAPES)})")
        if n.get("color", "navy") not in PAL:
            errs.append(f"node {n.get('id')}: unknown color {n.get('color')!r}")
        if n.get("status") and n["status"] not in sy.STATUS:
            errs.append(f"node {n.get('id')}: unknown status {n['status']!r}")
        if not (ad.ICONS / f"{n.get('icon', 'circle')}.svg").exists():
            errs.append(f"node {n.get('id')}: no icon {n.get('icon')!r}")
    for g in spec.get("groups", []):
        for k in ("id", "label", "x", "y", "w", "h"):
            if k not in g:
                errs.append(f"group {g.get('id', '?')}: needs {k!r}")
        if g.get("color", "blue") not in PAL:
            errs.append(f"group {g.get('id')}: unknown color {g.get('color')!r}")
        if g.get("status") and g["status"] not in sy.STATUS:
            errs.append(f"group {g.get('id')}: unknown status {g['status']!r}")
    for i, e in enumerate(spec.get("edges", [])):
        pts = e.get("path", [])
        name = (e.get("label") or f"edge {i + 1}").split("\n")[0]
        if len(pts) < 2:
            errs.append(f"arrow {name!r}: path needs at least two points")
            continue
        for p, q in zip(pts, pts[1:], strict=False):
            if p[0] != q[0] and p[1] != q[1]:
                errs.append(f"arrow {name!r}: {p} to {q} is diagonal; use right angles")
        if e.get("color", "navy") not in PAL:
            errs.append(f"arrow {name!r}: unknown color {e.get('color')!r}")
        for k in ("from", "to"):
            if k in e and e[k] not in [n.get("id") for n in spec["nodes"]]:
                errs.append(f"arrow {name!r}: {k} names no part {e[k]!r}")
        for s in e.get("steps", []):
            if not 1 <= s <= nsteps:
                errs.append(f"arrow {name!r}: step {s} isn't in steps (1 to {nsteps})")
    for st in spec.get("steps", []):
        if not (ad.ICONS / f"{st.get('icon', 'circle')}.svg").exists():
            errs.append(f"step {st.get('label')}: no icon {st.get('icon')!r}")
    return errs


def check(spec, lay):
    errs, warns = [], []
    W, H = lay["W"], lay["H"]
    nodes = lay["nodes"]
    names = {n["id"]: n["label"] for n in spec["nodes"]}
    for n in spec["nodes"]:
        g = nodes[n["id"]]
        if g["w"] + 0.5 < g["need"][0] or g["h"] + 0.5 < g["need"][1]:
            errs.append(f"{n['label']!r} is {g['w']:.0f}x{g['h']:.0f}; its text needs {g['need'][0]:.0f}x{g['need'][1]:.0f}")
        x, y, w, h = g["hit"]
        if x < 4 or y < 20 or x + w > W - 4 or y + h > H - 4:
            errs.append(f"{n['label']!r} runs off the canvas ({W}x{H})")
    ids = list(nodes)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if _hit(nodes[a]["hit"], nodes[b]["hit"], 6):
                errs.append(f"{names[a]!r} and {names[b]!r} overlap or touch")
            for pa, pb in (("pill", "hit"), ("hit", "pill")):
                if pa in nodes[a] and pb in nodes[b] and _hit(nodes[a][pa], nodes[b][pb], 2):
                    errs.append(f"a status pill on {names[a]!r} or {names[b]!r} hits the other")
    groups = spec.get("groups", [])
    for gr in groups:
        r = (gr["x"], gr["y"], gr["w"], gr["h"])
        for nid, g in nodes.items():
            x, y, w, h = g["hit"]
            inside = r[0] <= x and r[1] <= y and x + w <= r[0] + r[2] and y + h <= r[1] + r[3]
            if _hit(g["hit"], r) and not inside:
                errs.append(f"{names[nid]!r} straddles the edge of container {gr['label']!r}")
        tag, pill = lay["tags"][gr["id"]]
        for nid, g in nodes.items():
            if _hit(tag, g["hit"], 4) or (pill and _hit(pill, g["hit"], 4)):
                errs.append(f"container tag {gr['label']!r} hits {names[nid]!r}")
        if tag[0] + tag[2] + (pill[2] + 8 if pill else 0) > gr["x"] + gr["w"]:
            errs.append(f"container tag {gr['label']!r} is wider than its container")
    for i, a in enumerate(groups):
        for b in groups[i + 1:]:
            ra, rb = (a["x"], a["y"], a["w"], a["h"]), (b["x"], b["y"], b["w"], b["h"])
            inside = (ra[0] >= rb[0] and ra[1] >= rb[1] and ra[0] + ra[2] <= rb[0] + rb[2] and ra[1] + ra[3] <= rb[1] + rb[3]) or \
                     (rb[0] >= ra[0] and rb[1] >= ra[1] and rb[0] + rb[2] <= ra[0] + ra[2] and rb[1] + rb[3] <= ra[1] + ra[3])
            if _hit(ra, rb) and not inside:
                errs.append(f"containers {a['label']!r} and {b['label']!r} overlap without one holding the other")
    used = set()
    for ed in lay["edges"]:
        name = (ed["label"] or f"arrow {ed['i'] + 1}").split("\n")[0]
        used |= set(ed["steps"])
        for end, pt in (("start", ed["pts"][0]), ("end", ed["pts"][-1])):
            if not any(_touches(pt, g["hit"]) for g in nodes.values()):
                warns.append(f"arrow {name!r}: its {end} doesn't touch any part")
        for p, q in zip(ed["pts"], ed["pts"][1:], strict=False):
            for nid, g in nodes.items():
                if nid not in ed["ends"] and _seg_hits(p, q, g["hit"], -1):
                    errs.append(f"arrow {name!r} runs through {names[nid]!r}")
            for gid, (tag, pill) in lay["tags"].items():
                if _seg_hits(p, q, tag, -1) or (pill and _seg_hits(p, q, pill, -1)):
                    errs.append(f"arrow {name!r} runs through the tag of {gid!r}")
            if not (0 <= p[0] <= W and 0 <= p[1] <= H):
                errs.append(f"arrow {name!r} leaves the canvas at {p}")
        for bx, by in ed["badges"]:
            b = (bx - BADGE_R, by - BADGE_R, 2 * BADGE_R, 2 * BADGE_R)
            for nid, g in nodes.items():
                if _hit(b, g["hit"], 1):
                    errs.append(f"step number on {name!r} sits on {names[nid]!r}")
            for _gid, (tag, _pill) in lay["tags"].items():
                if _hit(b, tag, 1):
                    errs.append(f"step number on {name!r} sits on a container tag")
        if ed["lab"]:
            x, y, anc, lines = ed["lab"]
            box = label_box(x, y, anc, lines)
            if box[0] < 0 or box[1] < 0 or box[0] + box[2] > W or box[1] + box[3] > H:
                errs.append(f"label {name!r} runs off the canvas")
            for nid, g in nodes.items():
                if _hit(box, g["hit"]) or ("pill" in g and _hit(box, g["pill"])):
                    errs.append(f"label {name!r} sits on {names[nid]!r}")
            for o in lay["edges"]:
                for p, q in zip(o["pts"], o["pts"][1:], strict=False):
                    if _seg_hits(p, q, box, -1):
                        warns.append(f"label {name!r} is crossed by arrow {(o['label'] or str(o['i'] + 1)).splitlines()[0]!r}")
                        break
            for gr in groups:
                if any(_seg_hits(p, q, box, -1) for p, q in border_segs(gr)):
                    warns.append(f"label {name!r} sits on the border of container {gr['label']!r}")
    for c in lay["clashes"]:
        errs.append(f"label clash: no clear spot for {c!r} (give it 'at')")
    for k in range(1, len(spec.get("steps", [])) + 1):
        if k not in used:
            warns.append(f"step {k} isn't on any arrow")
    return sorted(set(errs), key=errs.index), sorted(set(warns), key=warns.index)


# ---------- SVG ----------
E = html.escape


def _icon(name, color, x, y, s, sw=1.8):
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({s / 24:.4f})" fill="none" stroke="#{color}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round">{sy._icon_inner(name)}</g>')


def _pill(box, status):
    t, f, c, b = sy.STATUS[status]
    x, y, w, h = box
    d = ' stroke-dasharray="3 2"' if status == "later" else ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="#{f}" stroke="#{b}"{d}/>'
            f'<text x="{x + w / 2:.1f}" y="{y + 12.5:.1f}" text-anchor="middle" class="pls" fill="#{c}">{t}</text>')


def _fill(n, c):
    f = n.get("fill", "white")
    return "FFFFFF" if f == "white" else (TINT[n.get("color", "navy")] if f == "tint" else col(f))


def node_svg(n, g):
    shape, c = n.get("shape", "tile"), col(n.get("color", "navy"))
    x, y, w, h = g["x"], g["y"], g["w"], g["h"]
    subs, fill, ic = _subs(n), _fill(n, None), n.get("icon", "circle")
    s = []
    if shape == "tile":
        big = n.get("big")
        isz = 34 if big else 28
        s += [f'<rect x="{x + 5}" y="{y + 5}" width="{w}" height="{h}" rx="10" fill="#E3E6E6"/>',
              f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#{fill}" stroke="#{c}" stroke-width="{1.8 if big else 1.4}"/>',
              _icon(ic, c, x + (w - isz) / 2, y + 12, isz),
              f'<text x="{x + w / 2:.1f}" y="{y + isz + 32}" text-anchor="middle" class="{"nmb" if big else "nm"}">{E(n["label"])}</text>']
        s += [f'<text x="{x + w / 2:.1f}" y="{y + isz + 50 + i * 16}" text-anchor="middle" class="sm">{E(t)}</text>' for i, t in enumerate(subs)]
    elif shape == "circle":
        cx, r = g["cx"], g["r"]
        s += [f'<circle cx="{cx:.1f}" cy="{y + r}" r="{r}" fill="#{fill}" stroke="#{c}" stroke-width="1.6"/>',
              _icon(ic, c, cx - r * 0.55, y + r * 0.45, r * 1.1, 1.6),
              f'<text x="{cx:.1f}" y="{y + 2 * r + 22}" text-anchor="middle" class="nm">{E(n["label"])}</text>']
        s += [f'<text x="{cx:.1f}" y="{y + 2 * r + 40 + i * 18}" text-anchor="middle" class="sm">{E(t)}</text>' for i, t in enumerate(subs)]
    elif shape == "chat":
        b = 70
        s += [f'<path d="M{x + 12} {y} h{w - 24} a12 12 0 0 1 12 12 v{b - 24} a12 12 0 0 1 -12 12 h{-(w - 76)} l-18 15 v-15 h-22 '
              f'a12 12 0 0 1 -12 -12 v{-(b - 24)} a12 12 0 0 1 12 -12z" fill="#{fill}" stroke="#{c}" stroke-width="1.4"/>',
              _icon(ic, c, x + 13, y + 12, 20), f'<text x="{x + 41}" y="{y + 28}" class="nm">{E(n["label"])}</text>']
        s += [f'<text x="{x + 15}" y="{y + 53 + i * 16}" class="sm">{E(t)}</text>' for i, t in enumerate(subs[:1])]
    elif shape == "window":
        s += [f'<rect x="{x + 5}" y="{y + 5}" width="{w}" height="{h}" rx="10" fill="#E3E6E6"/>',
              f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#{fill}" stroke="#{c}" stroke-width="1.4"/>',
              f'<line x1="{x}" y1="{y + 22}" x2="{x + w}" y2="{y + 22}" stroke="#D5DAD9"/>']
        s += [f'<circle cx="{x + 13 + i * 11}" cy="{y + 11}" r="3.3" fill="#D5DAD9"/>' for i in range(3)]
        s += [_icon(ic, c, x + 12, y + 32, 18), f'<text x="{x + 38}" y="{y + 47}" class="nm">{E(n["label"])}</text>',
              f'<rect x="{x + 14}" y="{y + 60}" width="{w - 28}" height="50" rx="4" fill="#F7F8F8" stroke="#E1E5E4"/>']
        for i, f in enumerate((0.78, 0.68, 0.84, 0.47)):
            s.append(f'<line x1="{x + 22}" y1="{y + 70 + i * 10}" x2="{x + 22 + (w - 44) * f:.0f}" y2="{y + 70 + i * 10}" stroke="#CDD3D2" stroke-width="3.5"/>')
        s.append(f'<rect x="{x + 18}" y="{y + 77}" width="{(w - 44) * 0.73:.0f}" height="9" fill="#FFD9A8"/>')
        s += [f'<text x="{x + 14}" y="{y + 132 + i * 16}" class="sm">{E(t)}</text>' for i, t in enumerate(subs[:1])]
    elif shape == "docs":
        for o in (12, 6, 0):
            s.append(f'<path d="M{x + o} {y + o} h{w - 16} l16 16 v{h - 16} h{-w}z" fill="#{fill}" stroke="#{c}" stroke-width="1.3"/>')
        s += [_icon(ic, c, x + 16, y + 16, 22), f'<text x="{x + 16}" y="{y + 60}" class="nm">{E(n["label"])}</text>']
        s += [f'<text x="{x + 16}" y="{y + 78 + i * 16}" class="sm">{E(t)}</text>' for i, t in enumerate(subs)]
    else:  # store
        ry = 16
        s += [f'<path d="M{x} {y + ry} v{h - 2 * ry} a{w / 2} {ry} 0 0 0 {w} 0 v{-(h - 2 * ry)}" fill="#{fill}" stroke="#{c}" stroke-width="1.4"/>',
              f'<ellipse cx="{x + w / 2}" cy="{y + ry}" rx="{w / 2}" ry="{ry}" fill="#{TINT[n.get("color", "navy")]}" stroke="#{c}" stroke-width="1.4"/>',
              _icon(ic, c, x + 14, y + 40, 20), f'<text x="{x + 42}" y="{y + 56}" class="nm">{E(n["label"])}</text>']
        s += [f'<text x="{x + 16}" y="{y + 80 + i * 17}" class="sm">{E(t)}</text>' for i, t in enumerate(subs)]
    if "pill" in g:
        s.append(_pill(g["pill"], n["status"]))
    return f'<g class="b" data-s="{sy.ds(g["steps"])}" data-id="{n["id"]}">' + "".join(s) + "</g>"


def _path_d(pts, r=10):
    d = f"M{pts[0][0]} {pts[0][1]}"
    for i in range(1, len(pts)):
        if i < len(pts) - 1:
            (ax, ay), (bx, by), (cx, cy) = pts[i - 1], pts[i], pts[i + 1]
            rr = min(r, abs(bx - ax) / 2 + abs(by - ay) / 2, abs(cx - bx) / 2 + abs(cy - by) / 2)
            ux, uy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
            vx, vy = (cx > bx) - (cx < bx), (cy > by) - (cy < by)
            d += f" L{bx - ux * rr} {by - uy * rr} Q{bx} {by} {bx + vx * rr} {by + vy * rr}"
        else:
            d += f" L{pts[i][0]} {pts[i][1]}"
    return d


def badge_color(ed):
    return C["orange"] if ed["color"] == C["orange"] else C["navy"]


def edge_svg(ed):
    c = ed["color"]
    da = ' stroke-dasharray="7 5"' if ed["dash"] else ""
    me = f' marker-end="url(#m{c})"' if ed["head"] else ""
    ms = f' marker-start="url(#m{c})"' if ed["both"] else ""
    g = [f'<g class="w" data-s="{sy.ds(ed["steps"])}"><path d="{_path_d(ed["pts"])}" fill="none" stroke="#{c}" stroke-width="2"{da}{me}{ms}/>']
    for (bx, by), n in zip(ed["badges"], ed["steps"], strict=False):
        g.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{BADGE_R}" fill="#{badge_color(ed)}" stroke="#fff" stroke-width="2.5"/>'
                 f'<text x="{bx:.1f}" y="{by + 4.5:.1f}" text-anchor="middle" class="bn">{n}</text>')
    if ed["lab"]:
        x, y, anc, lines = ed["lab"]
        fill = C["ink"] if c == C["navy"] else c
        g += [f'<text x="{x:.1f}" y="{y + i * LINE:.1f}" text-anchor="{anc}" class="al" fill="#{fill}">{E(t)}</text>' for i, t in enumerate(lines)]
    return "".join(g) + "</g>"


def group_svg(gr, lay):
    c = col(gr.get("color", "blue"))
    d = ' stroke-dasharray="6 4"' if gr.get("dashed") else ""
    bg = gr.get("bg", BG[gr.get("color", "blue")])
    (tx, ty, tw_, th), pill = lay["tags"][gr["id"]]
    s = (f'<rect x="{gr["x"]}" y="{gr["y"]}" width="{gr["w"]}" height="{gr["h"]}" rx="14" fill="#{bg}" stroke="#{c}" stroke-width="1.3"{d}/>'
         f'<rect x="{tx}" y="{ty}" width="{tw_:.1f}" height="{th}" rx="8" fill="#{c}"/>'
         f'<text x="{tx + 11}" y="{ty + 21}" class="{"tag2" if gr.get("small") else "tag"}" fill="#fff">{E(gr["label"])}</text>')
    if pill:
        s += _pill(pill, gr["status"])
    return s


def build_svg(spec, lay):
    cols = {ed["color"] for ed in lay["edges"]}
    defs = "".join(f'<marker id="m{c}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                   f'<path d="M0 0L10 5L0 10z" fill="#{c}"/></marker>' for c in cols)
    out = [f'<svg id="dg" viewBox="0 0 {lay["W"]} {lay["H"]}" width="{lay["W"]}" height="{lay["H"]}" xmlns="http://www.w3.org/2000/svg"><defs>{defs}</defs>']
    # nested containers draw after the ones that hold them
    groups = sorted(spec.get("groups", []), key=lambda g: -g["w"] * g["h"])
    out += [group_svg(g, lay) for g in groups]
    out += [edge_svg(ed) for ed in lay["edges"]]
    out += [node_svg(n, lay["nodes"][n["id"]]) for n in spec["nodes"]]
    return "".join(out) + "</svg>"


# ---------- HTML / PNG ----------
CSS = ("svg .nm{font-size:%spx;font-weight:700;fill:#%s} svg .nmb{font-size:%spx;font-weight:700;fill:#%s} svg .sm{font-size:%spx;fill:#%s} "
       "svg .al{font-size:%spx} svg .tag{font-size:%spx;font-weight:700} svg .tag2{font-size:%spx;font-weight:700} svg .bn{font-size:13px}")


def render_html(spec, lay, out):
    steps = spec.get("steps", [])

    def li(i, st):
        ico = (f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#{C["navy"]}" stroke-width="2" stroke-linecap="round" '
               f'stroke-linejoin="round">{sy._icon_inner(st.get("icon", "circle"))}</svg>')
        return f'<li data-s="{i}"><span class="n">{i}</span>{ico}<div><b>{E(st["label"])}</b><span>{E(st.get("text", ""))}</span></div></li>'
    used = sorted({n["status"] for n in spec["nodes"] if n.get("status")} | {g["status"] for g in spec.get("groups", []) if g.get("status")},
                  key=list(sy.STATUS).index)
    leg = "".join(f'<span>{_legend_pill(s)} {sy.STATUS_WORDS[s].lower() if s != "works" else "works today"}</span>' for s in used)
    details = {n["id"]: {"name": n["label"], "detail": n.get("detail", ""), "steps": lay["nodes"][n["id"]]["steps"], "status": n.get("status")}
               for n in spec["nodes"]}
    step_txt = {i + 1: [st["label"], st.get("detail", st.get("text", ""))] for i, st in enumerate(steps)}
    page = sy.PAGE.replace("</style>", (CSS % (NM, C["navy"], NMB, C["navy"], SM, C["muted"], AL, TAG, TAG2)) + "</style>")
    for k, v in {"TITLE": E(spec["title"]), "SENTENCE": E(spec.get("sentence", "")),
                 "FONTREG": Path(ad.font_file(False)).resolve().as_uri(), "FONTBOLD": Path(ad.font_file(True)).resolve().as_uri(),
                 "FONT": C["font"], "SIDE": str(SIDE_W), "W": str(lay["W"]), "STEPS": "".join(li(i + 1, st) for i, st in enumerate(steps)),
                 "LEGEND": leg, "D": json.dumps(details), "STEP": json.dumps(step_txt),
                 "LEGTITLE": E(spec.get("legend_title", "Marks:" if used else "")), "SW": json.dumps(sy.STATUS_WORDS)}.items():
        page = page.replace("%" + k + "%", v)
    for k, v in C.items():
        page = page.replace("%" + k + "%", v)
    page = page.replace("%orangeC%", C["orange"]).replace("%SVG%", build_svg(spec, lay))
    page = page.replace("Click a step or a box", "Click a step or a part")
    out.write_text(page, encoding="utf-8")


def _legend_pill(s):
    t, f, c, b = sy.STATUS[s]
    return (f'<b style="display:inline-block;background:#{f};color:#{c};border:1px solid #{b};border-radius:9px;'
            f'padding:0 7px;font-size:11px;line-height:16px">{t}</b>')


def render_png(html_path, out, lay):
    url = html_path.resolve().as_uri() + "?static"
    profile = Path(tempfile.gettempdir()) / "archdiag-browser"
    width = lay["W"] + SIDE_W + 80
    height = 24 + 90 + max(lay["H"] + 40, 60 + 70 * 8) + 30
    subprocess.run([ad.find_browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",  # noqa: S603
                    "--force-device-scale-factor=2", f"--window-size={width},{height}", "--virtual-time-budget=4000",
                    f"--screenshot={out}", url], check=True, capture_output=True, timeout=120)


# ---------- PPTX: 1 px = 1 pt, native shapes ----------
def render_pptx(spec, lay, out, render=True):
    from lxml import etree
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Pt

    OY = 84
    W, H = lay["W"], lay["H"]
    side_x = W + 24
    steps = spec.get("steps", [])
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(side_x + SIDE_W + 16), Pt(OY + max(H, 40 + 80 * len(steps)) + 10)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rgb = RGBColor.from_string

    def shape(kind, x, y, w, h, fill=None, line=None, dash=False, r=10, width=1.4):
        shp = s.shapes.add_shape(kind, Pt(x), Pt(y + OY), Pt(w), Pt(h))
        if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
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

    def rect(x, y, w, h, fill=None, line=None, dash=False, r=10, width=1.4):
        return shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill, line, dash, r, width)

    def oval(cx, cy, r, fill=None, line=None, width=1.4):
        return shape(MSO_SHAPE.OVAL, cx - r, cy - r, 2 * r, 2 * r, fill, line, width=width)

    def text(x, base, t, size, color, bold=False, anchor="start"):
        w = tw(t, size, bold) + 6
        left = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
        tb = s.shapes.add_textbox(Pt(left - (3 if anchor == "start" else 0)), Pt(base + OY - size), Pt(w), Pt(size * 1.3))
        tf = tb.text_frame
        tf.word_wrap = False
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.TOP
        par = tf.paragraphs[0]
        par.alignment = {"start": PP_ALIGN.LEFT, "middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}[anchor]
        run = par.add_run()
        run.text = t
        run.font.size, run.font.bold, run.font.name = Pt(size), bold, C["font"]
        run.font.color.rgb = rgb(color)

    def pic(name, color, x, y, size):
        s.shapes.add_picture(ad.icon_png(name, color), Pt(x), Pt(y + OY), Pt(size), Pt(size))

    def seg(p, q, color, dash=False, head=False, tail=False):
        c = s.shapes.add_connector(1, Pt(p[0]), Pt(p[1] + OY), Pt(q[0]), Pt(q[1] + OY))
        c.line.color.rgb = rgb(color)
        c.line.width = Pt(2)
        if dash:
            c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        ln = c.line._get_or_add_ln()  # noqa: SLF001 - python-pptx has no API for arrowheads
        for on, tag in ((tail, "a:headEnd"), (head, "a:tailEnd")):
            if on:
                e = etree.SubElement(ln, qn(tag))
                e.set("type", "triangle")
                e.set("w", "med")
                e.set("len", "med")

    def pill(box, status):
        t, f, c, b = sy.STATUS[status]
        x, y, w, h = box
        rect(x, y, w, h, f, b, dash=status == "later", r=h / 2, width=1)
        text(x + w / 2, y + 12.5, t, 10.5, c, True, "middle")

    text(24, 40 - OY, spec["title"], 30, C["navy"], True)
    if spec.get("sentence"):
        text(24, 68 - OY, spec["sentence"], 16, C["muted"])
    for gr in sorted(spec.get("groups", []), key=lambda g: -g["w"] * g["h"]):
        c = col(gr.get("color", "blue"))
        rect(gr["x"], gr["y"], gr["w"], gr["h"], gr.get("bg", BG[gr.get("color", "blue")]), c, dash=gr.get("dashed", False), r=14, width=1.3)
        (tx, ty, tw_, th), gp = lay["tags"][gr["id"]]
        rect(tx, ty, tw_, th, c, r=8)
        text(tx + 11, ty + 21, gr["label"], TAG2 if gr.get("small") else TAG, "FFFFFF", True)
        if gp:
            pill(gp, gr["status"])
    for ed in lay["edges"]:
        pts = ed["pts"]
        for i in range(len(pts) - 1):
            seg(pts[i], pts[i + 1], ed["color"], ed["dash"], head=ed["head"] and i == len(pts) - 2, tail=ed["both"] and i == 0)
        for (bx, by), n in zip(ed["badges"], ed["steps"], strict=False):
            oval(bx, by, BADGE_R, badge_color(ed), "FFFFFF", width=2.5)
            text(bx, by + 4.5, str(n), 13, "FFFFFF", True, "middle")
        if ed["lab"]:
            x, y, anc, lines = ed["lab"]
            for i, t in enumerate(lines):
                text(x, y + i * LINE, t, AL, C["ink"] if ed["color"] == C["navy"] else ed["color"], anchor=anc)
    for n in spec["nodes"]:
        g = lay["nodes"][n["id"]]
        shp, c = n.get("shape", "tile"), col(n.get("color", "navy"))
        x, y, w, h = g["x"], g["y"], g["w"], g["h"]
        subs, fill, ic = _subs(n), _fill(n, None), n.get("icon", "circle")
        if shp == "tile":
            big = n.get("big")
            isz = 34 if big else 28
            rect(x + 5, y + 5, w, h, "E3E6E6")
            rect(x, y, w, h, fill, c, width=1.8 if big else 1.4)
            pic(ic, c, x + (w - isz) / 2, y + 12, isz)
            text(x + w / 2, y + isz + 32, n["label"], NMB if big else NM, C["navy"], True, "middle")
            for i, t in enumerate(subs):
                text(x + w / 2, y + isz + 50 + i * 16, t, SM, C["muted"], anchor="middle")
        elif shp == "circle":
            cx, r = g["cx"], g["r"]
            oval(cx, y + r, r, fill, c, 1.6)
            pic(ic, c, cx - r * 0.55, y + r * 0.45, r * 1.1)
            text(cx, y + 2 * r + 22, n["label"], NM, C["navy"], True, "middle")
            for i, t in enumerate(subs):
                text(cx, y + 2 * r + 40 + i * 18, t, SM, C["muted"], anchor="middle")
        elif shp == "chat":
            b = shape(MSO_SHAPE.ROUNDED_RECTANGULAR_CALLOUT, x, y, w, 70, fill, c)
            b.adjustments[0], b.adjustments[1] = (58 - w / 2) / w, (85 - 35) / 70
            pic(ic, c, x + 13, y + 12, 20)
            text(x + 41, y + 28, n["label"], NM, C["navy"], True)
            for t in subs[:1]:
                text(x + 15, y + 53, t, SM, C["muted"])
        elif shp == "window":
            rect(x + 5, y + 5, w, h, "E3E6E6")
            rect(x, y, w, h, fill, c)
            seg((x, y + 22), (x + w, y + 22), "D5DAD9")
            for i in range(3):
                oval(x + 13 + i * 11, y + 11, 3.3, "D5DAD9")
            pic(ic, c, x + 12, y + 32, 18)
            text(x + 38, y + 47, n["label"], NM, C["navy"], True)
            rect(x + 14, y + 60, w - 28, 50, "F7F8F8", "E1E5E4", r=4, width=1)
            for i, f in enumerate((0.78, 0.68, 0.84, 0.47)):
                rect(x + 22, y + 68 + i * 10, (w - 44) * f, 3.5, "CDD3D2", r=0)
            rect(x + 18, y + 77, (w - 44) * 0.73, 9, "FFD9A8", r=0)
            for t in subs[:1]:
                text(x + 14, y + 132, t, SM, C["muted"])
        elif shp == "docs":
            for o in (12, 6, 0):
                shape(MSO_SHAPE.FOLDED_CORNER, x + o, y + o, w, h, fill, c, width=1.3)
            pic(ic, c, x + 16, y + 16, 22)
            text(x + 16, y + 60, n["label"], NM, C["navy"], True)
            for i, t in enumerate(subs):
                text(x + 16, y + 78 + i * 16, t, SM, C["muted"])
        else:
            shape(MSO_SHAPE.CAN, x, y, w, h, fill, c)
            pic(ic, c, x + 14, y + 40, 20)
            text(x + 42, y + 56, n["label"], NM, C["navy"], True)
            for i, t in enumerate(subs):
                text(x + 16, y + 80 + i * 17, t, SM, C["muted"])
        if "pill" in g:
            pill(g["pill"], n["status"])
    # step list
    text(side_x, 6, "THE RUN, STEP BY STEP", 14, C["navy"], True)
    yy = 26
    for i, st in enumerate(steps):
        oval(side_x + 10.5, yy + 10.5, 10.5, C["navy"])
        text(side_x + 10.5, yy + 15.5, str(i + 1), 12.5, "FFFFFF", True, "middle")
        pic(st.get("icon", "circle"), C["navy"], side_x + 28, yy + 2, 17)
        text(side_x + 52, yy + 15, st["label"], 14.5, C["navy"], True)
        lines = sy._wrap_px(st.get("text", ""), 13, SIDE_W - 56)
        for k, ln in enumerate(lines[:5]):
            text(side_x + 52, yy + 33 + k * 17, ln, 13, C["muted"])
        yy += 26 + 17 * min(5, len(lines)) + 10
    prs.save(out)
    if render:
        import os
        if os.name == "nt":
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",  # noqa: S603, S607
                            str(ad.SKILL / "bin" / "render_pptx.ps1"), "-File", str(out),
                            "-OutDir", str(out.parent / f"{out.stem}-renders")], check=True, capture_output=True, timeout=180)
