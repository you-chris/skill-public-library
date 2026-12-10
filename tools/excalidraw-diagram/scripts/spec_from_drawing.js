#!/usr/bin/env node
/**
 * Draft a build_diagram.js spec from an existing drawing, so a messy drawing
 * can be redrawn on the grid without retyping every label.
 *
 * Usage:
 *   node spec_from_drawing.js <drawing.md> > draft.json
 *
 * What it recovers: figures (from the large title texts), panels (big
 * rectangles holding boxes) with their titles and loose text, boxes with
 * label, shape, palette color and dashing, a row/col grid guessed from
 * positions, and arrows between boxes with their labels (bound, or the
 * nearest loose text). It is a draft: read it, simplify, then build.
 * Anything it could not place is listed under "unplaced".
 */
const { readDrawing, PALETTE } = require('./common.js');

const file = process.argv[2];
if (!file) { console.error('Usage: node spec_from_drawing.js <drawing.md>'); process.exit(1); }
const { data } = readDrawing(file);
const els = data.elements.filter(e => !e.isDeleted);
const byId = Object.fromEntries(els.map(e => [e.id, e]));

const SHAPES = ['rectangle', 'ellipse', 'diamond'];
const boundTextOf = e => els.find(t => t.type === 'text' && t.containerId === e.id);
const box = e => ({ x: e.x, y: e.y, w: e.width, h: e.height });
const inside = (a, b) => a.x >= b.x - 2 && a.y >= b.y - 2 && a.x + a.w <= b.x + b.w + 2 && a.y + a.h <= b.y + b.h + 2;

// ---- palette mapping by hue ----
function hsl(hex) {
  if (!hex || hex[0] !== '#' || hex.length < 7) return null;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn;
  if (d < 0.08) return { h: 0, s: 0, l };
  const s = d / (1 - Math.abs(2 * l - 1));
  let h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return { h: (h * 60 + 360) % 360, s, l };
}
function hueName(c) {
  if (!c || c.s < 0.15) return null;
  if (c.h < 20 || c.h >= 340) return 'red';
  if (c.h < 50) return 'orange';
  if (c.h < 170) return 'green';
  if (c.h < 260) return 'blue';
  return 'red';
}
function paletteOf(e) {
  const st = hsl(e.strokeColor), fi = hsl(e.backgroundColor);
  if (st && st.s < 0.15 && st.l > 0.45 && st.l < 0.8) return 'gray';
  return hueName(st) || (fi && fi.l < 0.97 ? hueName(fi) : null) || undefined;
}

// ---- nodes and panels ----
const labeled = els.filter(e => SHAPES.includes(e.type) && boundTextOf(e));
const plainRects = els.filter(e => SHAPES.includes(e.type) && !boundTextOf(e));
const panels = plainRects.filter(r => labeled.some(n => inside(box(n), box(r))));
// a background card covering everything is not a panel
const allBox = { x: Math.min(...els.map(e => e.x)), y: Math.min(...els.map(e => e.y)) };
const realPanels = panels.filter(r => !(Math.abs(r.x - allBox.x) < 2 && Math.abs(r.y - allBox.y) < 2 && labeled.every(n => inside(box(n), box(r)))));
const innermost = b => realPanels.filter(p => inside(b, box(p))).sort((a, c) => a.width * a.height - c.width * c.height)[0];

const freeTexts = els.filter(e => e.type === 'text' && !e.containerId);
const used = new Set();
const sizes = freeTexts.map(t => t.fontSize).sort((a, b) => b - a);
const titleSize = sizes.length ? sizes[0] * 0.8 : 99;
const titles = freeTexts.filter(t => t.fontSize >= titleSize && !innermost(box(t))).sort((a, b) => a.y - b.y);
titles.forEach(t => used.add(t.id));

const figures = (titles.length ? titles : [{ y: -Infinity, text: '' }]).map(t => ({ _y: t.y, title: t.text || undefined, panels: [], edges: [] }));
const figOf = y => { let f = figures[0]; for (const g of figures) if (g._y <= y + 5) f = g; return f; };

let nid = 0;
const nodeId = {};
const short = s => s.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 18) || 'n';
const panelSpec = new Map();
for (const p of realPanels.sort((a, b) => a.y - b.y || a.x - b.x)) {
  const f = figOf(p.y);
  const spec = { id: 'p' + (panelSpec.size + 1), _x: p.x, _y: p.y, nodes: [], color: paletteOf(p), dashed: p.strokeStyle === 'dashed' || undefined };
  panelSpec.set(p.id, spec);
  f.panels.push(spec);
}
const loose = { id: 'loose', nodes: [], _x: 0, _y: 0 };
for (const n of labeled) {
  const p = innermost(box(n));
  const target = p ? panelSpec.get(p.id) : (figOf(n.y).panels.find(x => x.id === 'loose') || (figOf(n.y).panels.push(Object.assign({}, loose, { nodes: [], border: false })), figOf(n.y).panels[figOf(n.y).panels.length - 1]));
  const t = boundTextOf(n);
  const id = short(t.text.split('\n')[0]) + '_' + (++nid);
  nodeId[n.id] = id;
  target.nodes.push({ id, label: t.text, shape: n.type === 'rectangle' ? undefined : n.type, color: paletteOf(n), dashed: n.strokeStyle === 'dashed' || undefined, _b: box(n) });
}
// panel titles and loose text
for (const t of freeTexts) {
  if (used.has(t.id)) continue;
  const p = innermost(box(t));
  if (!p) continue;
  const s = panelSpec.get(p.id);
  const firstNodeY = Math.min(...s.nodes.map(n => n._b.y), Infinity);
  if (!s.title && t.y < firstNodeY && t.y - p.y < 60) s.title = t.text;
  else s.text = (s.text ? s.text + '\n\n' : '') + t.text;
  used.add(t.id);
}
// subtitles/captions: free text outside panels
for (const t of freeTexts) {
  if (used.has(t.id)) continue;
  const f = figOf(t.y);
  if (!f.subtitle && t.y - f._y < 120) f.subtitle = t.text; else (f._loose = f._loose || []).push(t.text);
  used.add(t.id);
}

// ---- grid guess ----
function cluster(vals, tol) {
  const sorted = [...new Set(vals)].sort((a, b) => a - b), groups = [];
  for (const v of sorted) { const g = groups[groups.length - 1]; if (g && v - g[g.length - 1] <= tol) g.push(v); else groups.push([v]); }
  return v => groups.findIndex(g => g.includes(v));
}
for (const f of figures) {
  for (const p of f.panels) {
    const rowOf = cluster(p.nodes.map(n => Math.round(n._b.y)), 30);
    const colOf = cluster(p.nodes.map(n => Math.round(n._b.x + n._b.w / 2)), 50);
    p.nodes.forEach(n => { n.row = rowOf(Math.round(n._b.y)); n.col = colOf(Math.round(n._b.x + n._b.w / 2)); delete n._b; });
  }
  const prow = cluster(f.panels.map(p => Math.round(p._y)), 60);
  const rows = [];
  f.panels.forEach(p => (rows[prow(Math.round(p._y))] = rows[prow(Math.round(p._y))] || []).push(p));
  f.layout = rows.filter(Boolean).map(r => r.sort((a, b) => a._x - b._x).map(p => p.id));
  f.panels.forEach(p => { delete p._x; delete p._y; });
}

// ---- edges ----
const unplaced = [];
for (const a of els.filter(e => e.type === 'arrow')) {
  const s = a.startBinding && nodeId[a.startBinding.elementId], t = a.endBinding && nodeId[a.endBinding.elementId];
  const pts = a.points.map(([x, y]) => [a.x + x, a.y + y]);
  const mid = pts[Math.floor(pts.length / 2)];
  let label = (a.boundElements || []).map(b => byId[b.id]).filter(x => x && x.type === 'text').map(x => x.text)[0];
  if (!s || !t) { unplaced.push({ arrow: a.id, from: s || null, to: t || null, label }); continue; }
  const e = { from: s, to: t };
  if (label) e.label = label;
  if (a.strokeStyle === 'dashed') e.dashed = true;
  const col = paletteOf(a); if (col && col !== 'gray') e.color = col;
  figOf(Math.min(pts[0][1], mid[1])).edges.push(e);
}
// loose short texts near an arrow's middle are probably its label
for (const f of figures) for (const txt of (f._loose || [])) unplaced.push({ looseText: txt });
figures.forEach(f => { delete f._y; delete f._loose; });

const clean = JSON.parse(JSON.stringify({ replace: true, figures, unplaced }));
console.log(JSON.stringify(clean, null, 1));
