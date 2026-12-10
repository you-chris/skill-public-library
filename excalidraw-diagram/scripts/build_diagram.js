#!/usr/bin/env node
/**
 * Build or extend an Obsidian Excalidraw (.md) drawing from a JSON spec.
 *
 * Usage:
 *   node build_diagram.js <spec.json> <output.md>
 *
 * Layout is a grid: every box in a panel has the same width, every box in a
 * row the same height, gaps are fixed, labels keep real line breaks, arrows
 * run orthogonally with their labels bound to them, and colors come from a
 * small fixed palette. See references/spec-format.md for the spec.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { textSize, lineWidth, PALETTE, TEXT_GRAY, FONT, LINE_HEIGHT, readDrawing, LZString } = require('./common.js');

const SOURCE_TAG = 'https://github.com/zsviczian/obsidian-excalidraw-plugin/releases/tag/2.26.4';
const FONT_FAMILY = 2; // Helvetica: clean, and measurable (see common.js)

const [, , specPath, outPath] = process.argv;
if (!specPath || !outPath) {
  console.error('Usage: node build_diagram.js <spec.json> <output.md>');
  process.exit(1);
}
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));

// ---------- constants ----------
const GAP_X = spec.nodeGap || 40;          // between boxes in a row
const GAP_Y = spec.layerGap || 60;         // between rows of boxes
const GAP_Y_LABELED = 80;                  // between rows when an arrow label sits in the gap
const PANEL_PAD = 28;                      // inside a panel border
let PANEL_GAP = 40;                        // between panels (a figure can set panelGap)
const FIGURE_GAP = 140;                    // between stacked figures
const BOX_PAD_X = 18, BOX_PAD_Y = 14;      // text to box edge
const DEFAULT_TEXT_W = spec.nodeTextWidth || 250; // labels wrap past this
const LOOP_MARGIN = 36;                    // how far a back-edge loop sits outside the boxes

// ---------- ids, indices ----------
const newId = () => crypto.randomBytes(9).toString('base64').replace(/[+/=]/g, c => ({ '+': 'A', '/': 'B', '=': '' }[c]));
const rnd32 = () => Math.floor(Math.random() * 2147483647);
const INDEX_CHARS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz';
function incrementIndex(idx) {
  const chars = idx.split('');
  for (let i = chars.length - 1; i >= 0; i--) {
    const pos = INDEX_CHARS.indexOf(chars[i]);
    if (pos < INDEX_CHARS.length - 1) { chars[i] = INDEX_CHARS[pos + 1]; return chars.join(''); }
    chars[i] = INDEX_CHARS[0];
  }
  return INDEX_CHARS[0] + chars.join('');
}
let curIndex = 'a0';
const nextIndex = () => (curIndex = incrementIndex(curIndex));
const now = Date.now();

// ---------- text ----------
// Keep the author's line breaks; wrap any line longer than maxW at word boundaries.
function wrap(text, fontSize, maxW) {
  // the author's own lines win when they are only a bit too long; re-wrapping them leaves orphan words
  const lines = String(text).split('\n');
  if (lines.length > 1 && lines.every(l => lineWidth(l, fontSize) <= maxW * 1.4)) return lines.join('\n');
  const out = [];
  for (const raw of String(text).split('\n')) {
    if (lineWidth(raw, fontSize) <= maxW) { out.push(raw); continue; }
    let line = '';
    for (const word of raw.split(' ')) {
      const trial = line ? line + ' ' + word : word;
      if (line && lineWidth(trial, fontSize) > maxW) { out.push(line); line = word; }
      else line = trial;
    }
    out.push(line);
  }
  return out.join('\n');
}
const color = name => PALETTE[name] || PALETTE.default;
const PANEL_DEFAULT = { stroke: '#dee2e6', fill: '#f8f9fa' };

// ---------- element factories ----------
const base = () => ({
  angle: 0, fillStyle: 'solid', strokeWidth: 2, strokeStyle: 'solid', roughness: 0, opacity: 100,
  groupIds: [], frameId: null, seed: rnd32(), version: 1, versionNonce: rnd32(), isDeleted: false,
  updated: now, link: null, locked: false
});

function makeShape(type, x, y, w, h, opts) {
  opts = opts || {};
  return Object.assign(base(), {
    id: newId(), type, x, y, width: w, height: h,
    strokeColor: opts.stroke || PALETTE.default.stroke,
    backgroundColor: opts.fill || PALETTE.default.fill,
    strokeWidth: opts.strokeWidth || 2,
    strokeStyle: opts.dashed ? 'dashed' : 'solid',
    index: nextIndex(),
    roundness: type === 'rectangle' ? { type: 3 } : (type === 'diamond' ? { type: 2 } : null),
    boundElements: [],
    customData: opts.kind ? { excalidrawDiagramSkill: opts.kind } : undefined
  });
}

function makeText(x, y, text, fontSize, opts) {
  opts = opts || {};
  const sz = textSize(text, fontSize);
  return Object.assign(base(), {
    id: newId(), type: 'text', x, y, width: opts.width || sz.width, height: sz.height,
    strokeColor: opts.color || PALETTE.default.stroke, backgroundColor: 'transparent',
    strokeWidth: 1, index: nextIndex(), roundness: null, boundElements: null,
    text, rawText: text, originalText: text, fontSize, fontFamily: FONT_FAMILY,
    textAlign: opts.align || 'left', verticalAlign: opts.valign || 'top',
    containerId: opts.containerId || null, autoResize: true, lineHeight: LINE_HEIGHT, hasTextLink: false,
    customData: opts.kind ? { excalidrawDiagramSkill: opts.kind } : undefined
  });
}

function boundText(container, text, fontSize, textColor) {
  const sz = textSize(text, fontSize);
  const t = makeText(container.x + (container.width - sz.width) / 2, container.y + (container.height - sz.height) / 2,
    text, fontSize, { color: textColor, align: 'center', valign: 'middle', containerId: container.id, width: sz.width });
  container.boundElements.push({ type: 'text', id: t.id });
  return t;
}

function makeArrow(pts, fromEl, toEl, opts) {
  opts = opts || {};
  const [sx, sy] = pts[0];
  const rel = pts.map(([x, y]) => [x - sx, y - sy]);
  const xs = rel.map(p => p[0]), ys = rel.map(p => p[1]);
  const fp = (el, [px, py]) => [Math.min(1, Math.max(0, (px - el.x) / el.width)), Math.min(1, Math.max(0, (py - el.y) / el.height))];
  const a = Object.assign(base(), {
    id: newId(), type: 'arrow', x: sx, y: sy,
    width: Math.max(...xs) - Math.min(...xs) || 1, height: Math.max(...ys) - Math.min(...ys) || 1,
    strokeColor: opts.stroke || PALETTE.default.stroke, backgroundColor: 'transparent',
    strokeStyle: opts.dashed ? 'dashed' : 'solid', index: nextIndex(),
    roundness: null, boundElements: [], points: rel,
    startBinding: fromEl ? { elementId: fromEl.id, mode: 'orbit', fixedPoint: fp(fromEl, pts[0]) } : null,
    endBinding: toEl ? { elementId: toEl.id, mode: 'orbit', fixedPoint: fp(toEl, pts[pts.length - 1]) } : null,
    startArrowhead: opts.both ? 'arrow' : null, endArrowhead: 'arrow', elbowed: false,
    moveMidPointsWithElement: false, hasTextLink: false
  });
  if (fromEl) { fromEl.boundElements = fromEl.boundElements || []; fromEl.boundElements.push({ type: 'arrow', id: a.id }); }
  if (toEl) { toEl.boundElements = toEl.boundElements || []; toEl.boundElements.push({ type: 'arrow', id: a.id }); }
  return a;
}
// Excalidraw draws an arrow's bound label at the middle point (odd count) or
// the middle of the middle segment (even count).
function labelPoint(pts) {
  const n = pts.length;
  if (n % 2 === 1) return pts[(n - 1) / 2];
  return [(pts[n / 2 - 1][0] + pts[n / 2][0]) / 2, (pts[n / 2 - 1][1] + pts[n / 2][1]) / 2];
}
// Put the label on the last leg (labelPos "end") by splitting that leg so it
// becomes the middle segment Excalidraw labels.
function placeOnLastLeg(pts) {
  if (pts.length === 2 && pts[0][0] === pts[1][0]) {
    // a straight drop: add the same jog height its fan-out siblings use, so the labels line up
    const [p0, p3] = pts, my = p0[1] + Math.min((p3[1] - p0[1]) / 2, 40);
    pts = [p0, [p0[0], my], [p0[0], my + 1], p3];
  }
  if (pts.length !== 4) return pts;
  const [p0, p1, p2, p3] = pts;
  const at = t => [p2[0] + (p3[0] - p2[0]) * t, p2[1] + (p3[1] - p2[1]) * t];
  return [p0, p1, p2, at(0.75), at(0.9), p3];
}
function arrowLabel(arrow, pts, text) {
  const [cx, cy] = labelPoint(pts);
  const sz = textSize(text, FONT.edge);
  const t = makeText(cx - sz.width / 2, cy - sz.height / 2, text, FONT.edge,
    { color: TEXT_GRAY, align: 'center', valign: 'middle', containerId: arrow.id, width: sz.width, kind: 'edgeLabel' });
  arrow.boundElements.push({ type: 'text', id: t.id });
  return t;
}

// ---------- normalize the spec into figures > panels > nodes ----------
// A flat spec ({direction, nodes, edges}) is one borderless panel in one figure.
let figures;
if (spec.figures) figures = spec.figures;
else if (spec.panels) figures = [spec];
else figures = [{
  title: spec.title, subtitle: spec.subtitle, caption: spec.caption,
  panels: [{ id: '_main', border: false, direction: spec.direction, nodeWidth: spec.nodeWidth, nodes: spec.nodes || [], edges: [] }],
  edges: spec.edges || []
}];

// An edge is part of a fan-out when its source has 2+ labeled outgoing edges.
function fanOut(edges, e) { return edges.filter(x => x.from === e.from && x.label).length >= 2; }

// ---------- layout of one panel ----------
function layoutPanel(p) {
  const dir = p.direction === 'horizontal' ? 'horizontal' : 'vertical';
  const nodes = p.nodes || [];
  const textW = p.nodeTextWidth || DEFAULT_TEXT_W;
  const ids = new Set(nodes.map(n => n.id));
  const innerEdges = (p.edges || []).concat(p._figEdges || []).filter(e => ids.has(e.from) && ids.has(e.to));
  p._innerEdges = innerEdges;

  // size each node from its wrapped label
  for (const n of nodes) {
    n._shape = n.shape || 'rectangle';
    n._text = wrap(n.label, FONT.node, n.textWidth || textW * (n.colspan || 1));
    const t = textSize(n._text, FONT.node);
    if (n._shape === 'diamond') { n._w = t.width * 1.9 + 40; n._h = t.height * 1.9 + 30; }
    else if (n._shape === 'ellipse') { n._w = t.width * 1.45 + 40; n._h = t.height * 1.45 + 24; }
    else { n._w = t.width + 2 * BOX_PAD_X; n._h = t.height + 2 * BOX_PAD_Y; }
  }

  // grid positions: explicit row/col, or ranked by longest path
  const explicit = nodes.length && nodes.every(n => n.row !== undefined);
  if (!explicit) {
    const rank = {}; nodes.forEach(n => rank[n.id] = 0);
    const fwd = innerEdges.filter(e => !e.back);
    const inDeg = {}; nodes.forEach(n => inDeg[n.id] = 0); fwd.forEach(e => inDeg[e.to]++);
    const q = nodes.filter(n => !inDeg[n.id]).map(n => n.id), seen = new Set();
    while (q.length) {
      const id = q.shift(); seen.add(id);
      fwd.filter(e => e.from === id).forEach(e => { rank[e.to] = Math.max(rank[e.to], rank[id] + 1); if (--inDeg[e.to] === 0) q.push(e.to); });
    }
    nodes.forEach((n, i) => { if (!seen.has(n.id)) rank[n.id] = i; });
    const layers = [];
    nodes.forEach(n => (layers[rank[n.id]] = layers[rank[n.id]] || []).push(n));
    // barycenter sweeps to cut crossings
    const pos = {};
    const setPos = () => layers.forEach(l => l && l.forEach((n, i) => pos[n.id] = i - (l.length - 1) / 2));
    setPos();
    for (let sweep = 0; sweep < 4; sweep++) {
      for (let r = 1; r < layers.length; r++) {
        if (!layers[r]) continue;
        const bc = n => { const pr = fwd.filter(e => e.to === n.id).map(e => pos[e.from]).filter(v => v !== undefined); return pr.length ? pr.reduce((a, b) => a + b, 0) / pr.length : pos[n.id]; };
        layers[r].sort((a, b) => bc(a) - bc(b));
        setPos();
      }
    }
    const width = Math.max(...layers.filter(Boolean).map(l => l.length));
    layers.forEach((l, r) => l && l.forEach((n, i) => {
      const c = i + (width - l.length) / 2; // center short rows
      if (dir === 'vertical') { n.row = r; n.col = c; } else { n.col = r; n.row = c; }
    }));
  } else {
    const byRow = {};
    nodes.forEach(n => (byRow[n.row] = byRow[n.row] || []).push(n));
    Object.values(byRow).forEach(l => { let c = 0; l.forEach(n => { if (n.col === undefined) n.col = c; c = n.col + (n.colspan || 1); }); });
  }

  // one box width per panel; one box height per row
  let cellW = p.nodeWidth || Math.max(120, ...nodes.filter(n => !(n.colspan > 1)).map(n => n._w));
  if (!p.nodeWidth) for (const n of nodes.filter(n => n.colspan > 1)) cellW = Math.max(cellW, (n._w - GAP_X * (n.colspan - 1)) / n.colspan);
  for (const n of nodes) n._note = n.note ? wrap(n.note, FONT.note, (n.colspan || 1) * cellW) : null;
  const rows = [...new Set(nodes.map(n => n.row))].sort((a, b) => a - b);
  const boxH = {}, noteH = {};
  rows.forEach(r => {
    const inRow = nodes.filter(n => n.row === r);
    boxH[r] = Math.max(...inRow.map(n => n._h), (p._forceBoxH && p._forceBoxH[r]) || 0);
    noteH[r] = Math.max(0, ...inRow.map(n => n._note ? textSize(n._note, FONT.note).height + 8 : 0), (p._forceNoteH && p._forceNoteH[r]) || 0);
  });
  p._rowBoxH = boxH; p._rowNoteH = noteH;
  const labeled = innerEdges.some(e => e.label);
  const byIdN = Object.fromEntries(nodes.map(n => [n.id, n]));
  let gapX = p.colGap || GAP_X;
  for (const e of innerEdges) if (e.label && byIdN[e.from].row === byIdN[e.to].row)
    gapX = Math.max(gapX, textSize(e.label, FONT.edge).width + 36);
  p._gapX = gapX;
  let gapY = p.rowGap || (labeled ? GAP_Y_LABELED : GAP_Y);
  // labels on a fan-out's last leg need a taller gap
  if (!p.rowGap && innerEdges.some(e => e.label && fanOut(innerEdges, e))) gapY = Math.max(gapY, 120);
  const maxCol = Math.max(0, ...nodes.map(n => n.col + (n.colspan || 1)));
  // loops sit outside the grid; a labeled loop sits far enough out for its label
  p._loopRoom = 0;
  for (const e of innerEdges) if (e.back || e.side === 'right' || e.side === 'left') {
    e._off = e.loopOffset || Math.max(LOOP_MARGIN, e.label ? textSize(e.label, FONT.edge).width / 2 + 16 : 0);
    p._loopRoom = Math.max(p._loopRoom, e._off + 24);
  }

  const pad = p.border === false ? 0 : PANEL_PAD;
  const headerH = p.title ? textSize(p.title, FONT.section).height + 18 : 0;
  let y = pad + headerH;
  const rowY = {};
  rows.forEach(r => { rowY[r] = y; y += boxH[r] + noteH[r] + gapY; });
  // a loop that runs under the grid needs room before any panel text
  const belowRoom = innerEdges.some(e => e.side === 'below') ? (LOOP_MARGIN + 20) : 0;
  const gridH = rows.length ? y - gapY - (pad + headerH) + belowRoom : 0;

  p._textBlock = p.text ? wrap(p.text, FONT.caption, p.textWidth || 340) : null;
  const textSz = p._textBlock ? textSize(p._textBlock, FONT.caption) : { width: 0, height: 0 };
  p._gridW = maxCol ? maxCol * cellW + (maxCol - 1) * gapX : 0;
  const titleW = p.title ? textSize(p.title, FONT.section).width : 0;
  p._contentW = Math.max(p._gridW + 2 * p._loopRoom, textSz.width, titleW);
  p._w = p._contentW + 2 * pad;
  p._textY = pad + headerH + (rows.length ? gridH + 18 : 0);
  p._h = p._textY + textSz.height + pad - (p._textBlock ? 0 : (rows.length ? 18 : 0));
  p._pad = pad;
  nodes.forEach(n => {
    n._relX = n.col * (cellW + gapX);
    n._relY = rowY[n.row];
    n._boxW = (n.colspan || 1) * cellW + ((n.colspan || 1) - 1) * gapX;
    n._boxH = boxH[n.row];
  });
}

// ---------- layout of one figure ----------
function layoutFigure(f, originY, figureWidth) {
  PANEL_GAP = f.panelGap || spec.panelGap || 40;
  const panels = f.panels || [];
  const byId = Object.fromEntries(panels.map(p => [p.id, p]));
  const nodePanel = {};
  panels.forEach(p => (p.nodes || []).forEach(n => nodePanel[n.id] = p.id));
  // figure-level edges between nodes of one panel count for that panel's layout
  panels.forEach(p => p._figEdges = (f.edges || []).filter(e => nodePanel[e.from] === p.id && nodePanel[e.to] === p.id));
  panels.forEach(layoutPanel);
  const get = id => { if (!byId[id]) throw new Error('layout names unknown panel ' + id); return byId[id]; };
  // a layout row lists columns; a column is a panel id or a list of ids stacked top to bottom
  const rows = (f.layout || panels.map(p => [p.id])).map(r => r.map(c => (Array.isArray(c) ? c : [c]).map(get)));

  // alignRows: side-by-side single panels share each grid row's height, so rows read across
  if (f.alignRows) for (const r of rows) {
    const singles = r.filter(c => c.length === 1).map(c => c[0]);
    const fb = {}, fn = {};
    singles.forEach(p => Object.entries(p._rowBoxH).forEach(([k, v]) => { fb[k] = Math.max(fb[k] || 0, v); fn[k] = Math.max(fn[k] || 0, p._rowNoteH[k]); }));
    singles.forEach(p => { p._forceBoxH = fb; p._forceNoteH = fn; layoutPanel(p); });
  }

  const colW = c => Math.max(...c.map(p => p._w));
  const colH = c => c.reduce((s, p) => s + p._h, 0) + PANEL_GAP * (c.length - 1);
  const rowWidths = rows.map(r => r.reduce((s, c) => s + colW(c), 0) + PANEL_GAP * (r.length - 1));
  let W = Math.max(figureWidth || 0, ...rowWidths);
  if (f.title) W = Math.max(W, textSize(f.title, FONT.title).width);

  const els = [];
  let y = originY;
  if (f.title) { els.push(makeText(0, y, f.title, FONT.title, { kind: 'title' })); y += textSize(f.title, FONT.title).height + 8; }
  if (f.subtitle) {
    const sub = wrap(f.subtitle, FONT.subtitle, W);
    els.push(makeText(0, y, sub, FONT.subtitle, { color: TEXT_GRAY, kind: 'subtitle' }));
    y += textSize(sub, FONT.subtitle).height;
  }
  if (f.title || f.subtitle) y += 28;

  rows.forEach((r, ri) => {
    // stretch columns so every row spans the figure width; one height per row
    const extra = W - rowWidths[ri];
    const totalW = r.reduce((s, c) => s + colW(c), 0);
    const h = Math.max(...r.map(colH));
    let x = 0;
    r.forEach(c => {
      const w = colW(c) + extra * (colW(c) / totalW);
      let yy = y;
      const spare = h - colH(c);
      c.forEach((p, i) => {
        p._x = x; p._y = yy; p._w = w;
        if (i === c.length - 1) p._h += spare; // the last panel in a column takes the spare height
        yy += p._h + PANEL_GAP;
      });
      x += w + PANEL_GAP;
    });
    y += h + PANEL_GAP;
  });
  y -= PANEL_GAP;
  if (f.caption) {
    const cap = wrap(f.caption, FONT.caption, W);
    els.push(makeText(0, y + 16, cap, FONT.caption, { color: TEXT_GRAY, kind: 'caption' }));
    y += 16 + textSize(cap, FONT.caption).height;
  }
  return { els, bottom: y, width: W };
}

// ---------- routing ----------
// Orthogonal paths. To a lower row: bottom to top, straight if the boxes
// overlap sideways, else one horizontal jog in the gap below the source.
// Same row: side to side. Back edges (to a row above, or `side`): a loop
// outside the boxes on the right/left, or below.
function route(a, b, e) {
  const A = { x: a.x, y: a.y, w: a.width, h: a.height }, B = { x: b.x, y: b.y, w: b.width, h: b.height };
  const acx = A.x + A.w / 2, bcx = B.x + B.w / 2;
  const acy = A.y + A.h * (e.fromY !== undefined ? e.fromY : 0.5), bcy = B.y + B.h * (e.toY !== undefined ? e.toY : 0.5);
  const off = e._off || e.loopOffset || LOOP_MARGIN;
  const lane = e.lane || 0;
  let side = e.side;
  if (!side && (e.back || B.y + B.h <= A.y - 1)) side = 'right';
  if (side === 'right') { const X = Math.max(A.x + A.w, B.x + B.w) + off; return [[A.x + A.w, acy], [X, acy], [X, bcy], [B.x + B.w, bcy]]; }
  if (side === 'left') { const X = Math.min(A.x, B.x) - off; return [[A.x, acy], [X, acy], [X, bcy], [B.x, bcy]]; }
  if (side === 'up') { // up out of the top, then sideways into the target (label sits on the climb)
    const ex = bcx > acx ? B.x : B.x + B.w, top = A.y;
    return [[acx, top], [acx, (top + bcy) / 2], [acx, bcy], [ex, bcy]];
  }
  if (side === 'below') { const Y = Math.max(A.y + A.h, B.y + B.h) + off; return [[acx, A.y + A.h], [acx, Y], [bcx, Y], [bcx, B.y + B.h]]; }
  if (side === 'across') {
    const right = bcx > acx;
    const sx = right ? A.x + A.w : A.x, ex = right ? B.x : B.x + B.w;
    const lo = Math.max(A.y, B.y) + 10, hi = Math.min(A.y + A.h, B.y + B.h) - 10;
    if (lo <= hi && !lane) { const yy = (Math.max(lo, Math.min(hi, acy)) + Math.max(lo, Math.min(hi, bcy))) / 2; return [[sx, yy], [ex, yy]]; }
    const mx = (e._gapMid !== undefined ? e._gapMid : (sx + ex) / 2) + lane;
    return [[sx, acy], [mx, acy], [mx, bcy], [ex, bcy]];
  }
  if (B.y >= A.y + A.h - 1) {
    const lo = Math.max(A.x, B.x) + 14, hi = Math.min(A.x + A.w, B.x + B.w) - 14;
    if (lo <= hi) { const x = (Math.max(lo, Math.min(hi, acx)) + Math.max(lo, Math.min(hi, bcx))) / 2; return [[x, A.y + A.h], [x, B.y]]; }
    const gap = B.y - (A.y + A.h);
    const my = A.y + A.h + Math.min(gap / 2, e.jog || 40) + lane;
    return [[acx, A.y + A.h], [acx, my], [bcx, my], [bcx, B.y]];
  }
  const right = bcx > acx;
  const sx = right ? A.x + A.w : A.x, ex = right ? B.x : B.x + B.w;
  const lo = Math.max(A.y, B.y) + 10, hi = Math.min(A.y + A.h, B.y + B.h) - 10;
  if (lo <= hi) { const yy = (Math.max(lo, Math.min(hi, acy)) + Math.max(lo, Math.min(hi, bcy))) / 2; return [[sx, yy], [ex, yy]]; }
  const mx = (sx + ex) / 2 + lane;
  return [[sx, acy], [mx, acy], [mx, bcy], [ex, bcy]];
}

// ---------- extend mode ----------
// An existing drawing is extended below its content unless spec.replace is true.
let existing = null, existingEls = [], header = null;
const existingByLabel = {};
const norm = s => String(s).replace(/\s+/g, ' ').trim().toLowerCase();
if (fs.existsSync(outPath)) {
  const { content, data } = readDrawing(outPath);
  const hm = content.match(/^([\s\S]*?)## Text Elements/);
  header = hm ? hm[1] : null;
  if (data && !spec.replace) {
    existing = data;
    existingEls = data.elements.filter(e => !e.isDeleted);
    for (const t of existingEls) if (t.type === 'text' && t.containerId) {
      const c = existingEls.find(e => e.id === t.containerId);
      if (c && c.type !== 'arrow') existingByLabel[norm(t.rawText || t.text)] = c;
    }
    const idx = existingEls.map(e => e.index).filter(Boolean).sort();
    if (idx.length) curIndex = idx[idx.length - 1];
  }
}

// ---------- build ----------
const newEls = [];
const shapeById = {};
let originY = 0, originX = 0;
if (existing) {
  originX = Math.min(...existingEls.map(e => e.x));
  originY = Math.max(...existingEls.map(e => e.y + (e.height || 0))) + FIGURE_GAP;
}

const sharedWidth = Math.max(spec.width || 0, ...figures.map(f => layoutFigure(f, 0, 0).width));
const panelOf = {};
for (const f of figures) {
  const { els, bottom } = layoutFigure(f, originY, sharedWidth);
  f.panels.forEach(p => (p.nodes || []).forEach(n => panelOf[n.id] = p));
  els.forEach(e => { e.x += originX; newEls.push(e); });
  for (const p of f.panels) {
    p._x += originX;
    if (p.border !== false) {
      const pc = p.color ? color(p.color) : PANEL_DEFAULT;
      newEls.push(makeShape('rectangle', p._x, p._y, p._w, p._h,
        { stroke: pc.stroke, fill: p.color ? pc.fill : PANEL_DEFAULT.fill, strokeWidth: 1, dashed: p.dashed, kind: 'panel' }));
    }
    if (p.title) newEls.push(makeText(p._x + p._pad, p._y + p._pad - 6, p.title, FONT.section,
      { color: p.color ? color(p.color).stroke : TEXT_GRAY, kind: 'panelTitle' }));
    // center the grid inside the (possibly stretched) panel
    const gridX = p._x + (p._w - p._gridW) / 2;
    for (const n of p.nodes || []) {
      const c = color(n.color);
      const type = n._shape === 'diamond' ? 'diamond' : n._shape === 'ellipse' ? 'ellipse' : 'rectangle';
      let bw = n._boxW, bh = n._boxH, dx = 0, dy = 0;
      if (type !== 'rectangle') { bw = Math.min(n._boxW, n._w); bh = Math.min(n._boxH, n._h); dx = (n._boxW - bw) / 2; dy = (n._boxH - bh) / 2; }
      const el = makeShape(type, gridX + n._relX + dx, p._y + n._relY + dy, bw, bh,
        { stroke: c.stroke, fill: c.fill, dashed: n.dashed });
      shapeById[n.id] = el;
      newEls.push(el, boundText(el, n._text, FONT.node, n.color === 'gray' ? TEXT_GRAY : PALETTE.default.stroke));
      if (n._note) newEls.push(makeText(el.x, el.y + el.height + 6, n._note, FONT.note, { color: TEXT_GRAY, kind: 'note' }));
    }
    if (p._textBlock) newEls.push(makeText(p._x + p._pad, p._y + p._textY, p._textBlock, FONT.caption, { kind: 'panelText' }));
  }
  const allEdges = (f.edges || []).concat(...f.panels.map(p => p.edges || []));
  for (const e of allEdges) {
    const resolve = ref => shapeById[ref] || existingByLabel[norm(ref)];
    const a = resolve(e.from), b = resolve(e.to);
    if (!a || !b) throw new Error(`Edge ${e.from} -> ${e.to}: no node with that id, and no existing shape with that label`);
    const pa = panelOf[e.from], pb = panelOf[e.to];
    if (e.side === 'across' && pa && pb && pa !== pb && e.gapX === undefined) {
      e._gapMid = pb._x > pa._x ? pb._x - (f.panelGap || spec.panelGap || 40) / 2 : pb._x + pb._w + (f.panelGap || spec.panelGap || 40) / 2;
    }
    let pts = route(a, b, e);
    const labelPos = e.labelPos || (!e.side && !e.back && fanOut(allEdges, e) ? 'end' : 'middle');
    if (e.label && labelPos === 'end') pts = placeOnLastLeg(pts);
    const arrow = makeArrow(pts, a, b, { stroke: e.color ? color(e.color).stroke : PALETTE.default.stroke, dashed: e.dashed, both: e.both });
    newEls.push(arrow);
    if (e.label) newEls.push(arrowLabel(arrow, pts, e.label));
  }
  originY = bottom + FIGURE_GAP;
}

// label an arrow already in the file (extend mode): bind the label to it
for (const le of spec.labelExistingEdges || []) {
  const a = existingByLabel[norm(le.from)], b = existingByLabel[norm(le.to)];
  const arrow = a && b && existingEls.find(el => el.type === 'arrow' && el.startBinding && el.startBinding.elementId === a.id && el.endBinding && el.endBinding.elementId === b.id);
  if (!arrow) throw new Error(`labelExistingEdges: no arrow from "${le.from}" to "${le.to}"`);
  arrow.boundElements = arrow.boundElements || [];
  newEls.push(arrowLabel(arrow, arrow.points.map(([x, y]) => [arrow.x + x, arrow.y + y]), le.label));
}

// ---------- write ----------
const doc = existing || {
  type: 'excalidraw', version: 2, source: SOURCE_TAG, elements: [],
  appState: {
    theme: 'light', viewBackgroundColor: '#ffffff', currentItemStrokeColor: '#1e1e1e',
    currentItemBackgroundColor: 'transparent', currentItemFillStyle: 'solid', currentItemStrokeWidthKey: 'medium',
    currentItemStrokeVariability: 'constant', currentItemStrokeStyle: 'solid', currentItemRoughness: 0,
    currentItemOpacity: 100, currentItemFontFamily: FONT_FAMILY, currentItemFontSize: 18, currentItemTextAlign: 'left',
    currentItemStartArrowhead: null, currentItemEndArrowhead: 'arrow', currentItemArrowType: 'sharp',
    currentItemFrameRole: null, scrollX: 0, scrollY: 0, zoom: { value: 1 }, currentItemRoundness: 'round',
    gridSize: 20, gridStep: 5, gridModeEnabled: false,
    gridColor: { Bold: 'rgba(217, 217, 217, 0.5)', Regular: 'rgba(230, 230, 230, 0.5)' },
    currentStrokeOptions: null,
    frameRendering: { enabled: true, clip: true, name: true, outline: true, markerName: true, markerEnabled: true },
    objectsSnapModeEnabled: false,
    activeTool: { type: 'selection', customType: null, locked: false, fromSelection: false, lastActiveTool: null },
    disableContextMenu: false, bindingPreference: 'enabled', isBindingEnabled: true,
    isMidpointSnappingEnabled: true, boxSelectionMode: 'contain'
  },
  files: {}
};
doc.elements = existing ? doc.elements.concat(newEls) : newEls;
doc.elements.forEach(e => { if (e.customData === undefined) delete e.customData; });

const compressed = LZString.compressToBase64(JSON.stringify(doc));
const wrapped = compressed.match(/.{1,256}/g).join('\n\n');
// Obsidian's plugin reads this list back into the drawing, so keep real line breaks.
const textSection = doc.elements.filter(e => e.type === 'text' && !e.isDeleted).map(e => `${e.rawText || e.text} ^${e.id}`).join('\n\n');
const head = header || `---

excalidraw-plugin: parsed
tags: [excalidraw]

---
==⚠  Switch to EXCALIDRAW VIEW in the MORE OPTIONS menu of this document. ⚠== You can decompress Drawing data with the command palette: 'Decompress current Excalidraw file'. For more info check in plugin settings under 'Saving'


# Excalidraw Data

`;
const md = `${head}## Text Elements
${textSection}

%%
## Drawing
\`\`\`compressed-json
${wrapped}
\`\`\`
%%`;
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, md);
console.log(JSON.stringify({
  ok: true, mode: existing ? 'extend' : (spec.replace ? 'replace' : 'create'),
  figures: figures.length, nodes: Object.keys(shapeById).length,
  totalElements: doc.elements.length, outPath
}, null, 2));
