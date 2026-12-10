#!/usr/bin/env node
/**
 * Render an Obsidian Excalidraw (.md) drawing to PNG so it can be looked at,
 * and lint it for the usual mess (text overflowing boxes, overlapping boxes,
 * arrows crossing, loose arrow labels).
 *
 * Usage:
 *   node render_diagram.js <drawing.md> [out.png] [--scale 1] [--max-width 2000]
 *
 * Draws the elements to SVG itself (rectangles, ellipses, diamonds, lines,
 * arrows, text), then screenshots it with headless Chrome. Clean strokes, no
 * hand-drawn wobble, so it shows layout rather than Excalidraw's exact look.
 * Prints a JSON lint report; writes out.svg next to out.png.
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { textSize, readDrawing, LINE_HEIGHT } = require('./common.js');

const CHROME_PATHS = [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome'
];

const args = process.argv.slice(2);
const opt = (name, def) => { const i = args.indexOf(name); if (i < 0) return def; const v = args[i + 1]; args.splice(i, 2); return v; };
const scaleArg = opt('--scale', null);
const maxWidth = Number(opt('--max-width', 2000));
const [mdPath, outArg] = args;
if (!mdPath) { console.error('Usage: node render_diagram.js <drawing.md> [out.png] [--scale N] [--max-width PX]'); process.exit(1); }
const outPng = path.resolve(outArg || mdPath.replace(/\.md$/i, '') + '.png');
const outSvg = outPng.replace(/\.png$/i, '.svg');

const { data } = readDrawing(mdPath);
if (!data) { console.error('No drawing block found in ' + mdPath); process.exit(1); }
const els = data.elements.filter(e => !e.isDeleted);
const byId = Object.fromEntries(els.map(e => [e.id, e]));

// ---------- geometry ----------
function absPoints(a) { return a.points.map(([px, py]) => [a.x + px, a.y + py]); }
function arrowLabelCenter(a) {
  const p = absPoints(a), n = p.length;
  if (n % 2 === 1) return p[(n - 1) / 2];
  const A = p[n / 2 - 1], B = p[n / 2];
  return [(A[0] + B[0]) / 2, (A[1] + B[1]) / 2];
}
function bbox(e) {
  if (e.type === 'arrow' || e.type === 'line') {
    const p = absPoints(e);
    const xs = p.map(q => q[0]), ys = p.map(q => q[1]);
    return { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) };
  }
  return { x: e.x, y: e.y, w: e.width || 0, h: e.height || 0 };
}

let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
for (const e of els) {
  const b = bbox(e);
  minX = Math.min(minX, b.x); minY = Math.min(minY, b.y);
  maxX = Math.max(maxX, b.x + b.w); maxY = Math.max(maxY, b.y + b.h);
}
const PAD = 40;
minX -= PAD; minY -= PAD; maxX += PAD; maxY += PAD;
const W = Math.ceil(maxX - minX), H = Math.ceil(maxY - minY);

// ---------- SVG ----------
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function fontFor(f) {
  if (f === 3 || f === 8) return 'Consolas, monospace';
  if (f === 1 || f === 5) return '"Comic Sans MS", "Segoe Print", cursive'; // hand-drawn fonts
  return 'Helvetica, Arial, sans-serif';
}
function dash(e) {
  if (e.strokeStyle === 'dashed') return ` stroke-dasharray="${8 + e.strokeWidth * 2},${6 + e.strokeWidth}"`;
  if (e.strokeStyle === 'dotted') return ` stroke-dasharray="2,${4 + e.strokeWidth}"`;
  return '';
}
function fill(e) { return (!e.backgroundColor || e.backgroundColor === 'transparent') ? 'none' : e.backgroundColor; }
function op(e) { return e.opacity != null && e.opacity < 100 ? ` opacity="${e.opacity / 100}"` : ''; }

function drawText(e) {
  const fs_ = e.fontSize || 20;
  const lines = String(e.text != null ? e.text : '').split('\n');
  const lh = fs_ * (e.lineHeight || LINE_HEIGHT);
  let cx, top, anchor;
  const c = e.containerId && byId[e.containerId];
  const totalH = lines.length * lh;
  if (c && (c.type === 'arrow' || c.type === 'line')) {
    const [mx, my] = arrowLabelCenter(c);
    const tw = textSize(e.text, fs_).width;
    cx = mx; top = my - totalH / 2; anchor = 'middle';
    var bg = `<rect x="${mx - tw / 2 - 4}" y="${top - 2}" width="${tw + 8}" height="${totalH + 4}" fill="#ffffff"/>`;
  } else if (c) {
    cx = c.x + c.width / 2; anchor = 'middle';
    top = e.verticalAlign === 'top' ? c.y + 8 : c.y + (c.height - totalH) / 2;
    if (e.textAlign === 'left') { cx = c.x + 10; anchor = 'start'; }
  } else {
    top = e.y;
    if (e.textAlign === 'center') { cx = e.x + e.width / 2; anchor = 'middle'; }
    else if (e.textAlign === 'right') { cx = e.x + e.width; anchor = 'end'; }
    else { cx = e.x; anchor = 'start'; }
  }
  const tspans = lines.map((l, i) =>
    `<tspan x="${cx}" y="${top + i * lh + fs_ * 0.95}">${esc(l) || ' '}</tspan>`).join('');
  return `${bg || ''}<text font-family='${fontFor(e.fontFamily)}' font-size="${fs_}" fill="${e.strokeColor}" text-anchor="${anchor}"${op(e)}>${tspans}</text>`;
}

function arrowHead(tip, from, kind, color, sw) {
  if (!kind) return '';
  const ang = Math.atan2(tip[1] - from[1], tip[0] - from[0]);
  const L = 12 + sw * 2, spread = 0.45;
  const p1 = [tip[0] - L * Math.cos(ang - spread), tip[1] - L * Math.sin(ang - spread)];
  const p2 = [tip[0] - L * Math.cos(ang + spread), tip[1] - L * Math.sin(ang + spread)];
  if (kind === 'triangle') return `<polygon points="${tip} ${p1} ${p2}" fill="${color}"/>`;
  return `<polyline points="${p1} ${tip} ${p2}" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"/>`;
}

const parts = [];
const sorted = [...els].sort((a, b) => (a.index || '') < (b.index || '') ? -1 : 1);
for (const e of sorted) {
  const sw = e.strokeWidth || 2, st = e.strokeColor || '#1e1e1e';
  const common = `stroke="${st}" stroke-width="${sw}" fill="${fill(e)}"${dash(e)}${op(e)}`;
  if (e.type === 'rectangle' || e.type === 'frame' || e.type === 'image' || e.type === 'embeddable') {
    const r = e.roundness ? Math.min(16, Math.min(e.width, e.height) * 0.15) : 0;
    parts.push(`<rect x="${e.x}" y="${e.y}" width="${e.width}" height="${e.height}" rx="${r}" ${common}/>`);
  } else if (e.type === 'ellipse') {
    parts.push(`<ellipse cx="${e.x + e.width / 2}" cy="${e.y + e.height / 2}" rx="${e.width / 2}" ry="${e.height / 2}" ${common}/>`);
  } else if (e.type === 'diamond') {
    const { x, y, width: w, height: h } = e;
    parts.push(`<polygon points="${x + w / 2},${y} ${x + w},${y + h / 2} ${x + w / 2},${y + h} ${x},${y + h / 2}" ${common} stroke-linejoin="round"/>`);
  } else if (e.type === 'arrow' || e.type === 'line') {
    const p = absPoints(e);
    parts.push(`<polyline points="${p.map(q => q.join(',')).join(' ')}" stroke="${st}" stroke-width="${sw}" fill="none"${dash(e)}${op(e)} stroke-linejoin="round" stroke-linecap="round"/>`);
    if (e.type === 'arrow') {
      parts.push(arrowHead(p[p.length - 1], p[p.length - 2], e.endArrowhead, st, sw));
      parts.push(arrowHead(p[0], p[1], e.startArrowhead, st, sw));
    }
  } else if (e.type === 'freedraw') {
    const p = absPoints(e);
    parts.push(`<polyline points="${p.map(q => q.join(',')).join(' ')}" stroke="${st}" stroke-width="${sw}" fill="none"/>`);
  }
}
// Text last so arrows never cover it.
for (const e of sorted) if (e.type === 'text') parts.push(drawText(e));

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="${minX} ${minY} ${W} ${H}">
<rect x="${minX}" y="${minY}" width="${W}" height="${H}" fill="#ffffff"/>
${parts.join('\n')}
</svg>`;
fs.mkdirSync(path.dirname(outPng), { recursive: true });
fs.writeFileSync(outSvg, svg);

// ---------- screenshot ----------
const scale = scaleArg ? Number(scaleArg) : Math.min(2, maxWidth / W);
const html = outPng.replace(/\.png$/i, '.render.html');
fs.writeFileSync(html, `<html><body style="margin:0;background:#fff"><div style="width:${W}px;height:${H}px">${svg}</div></body></html>`);
const chrome = CHROME_PATHS.find(p => fs.existsSync(p));
if (!chrome) { console.error('Chrome not found; SVG written to ' + outSvg); process.exit(2); }
execFileSync(chrome, ['--headless=new', '--disable-gpu', '--hide-scrollbars',
  `--force-device-scale-factor=${scale}`, `--window-size=${W},${H}`,
  `--screenshot=${outPng}`, 'file:///' + html.replace(/\\/g, '/')], { stdio: 'ignore' });
fs.unlinkSync(html);

// ---------- lint ----------
const issues = [];
const label = e => {
  const t = els.find(x => x.type === 'text' && x.containerId === e.id);
  return t ? JSON.stringify(t.text.split('\n')[0]) : `${e.type} ${e.id}`;
};
const shapes = els.filter(e => ['rectangle', 'ellipse', 'diamond'].includes(e.type));
for (const t of els.filter(e => e.type === 'text' && e.containerId)) {
  const c = byId[t.containerId];
  if (!c || c.type === 'arrow') continue;
  const sz = textSize(t.text, t.fontSize || 20);
  const usableW = c.type === 'diamond' ? c.width * 0.55 : c.type === 'ellipse' ? c.width * 0.75 : c.width - 16;
  const usableH = c.type === 'diamond' ? c.height * 0.6 : c.type === 'ellipse' ? c.height * 0.75 : c.height - 8;
  if (sz.width > usableW + 1 || sz.height > usableH + 1) issues.push(`text overflows ${label(c)} (${sz.width}x${sz.height} in ${Math.round(usableW)}x${Math.round(usableH)})`);
}
const inside = (a, b) => a.x >= b.x - 1 && a.y >= b.y - 1 && a.x + a.w <= b.x + b.w + 1 && a.y + a.h <= b.y + b.h + 1;
const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
for (let i = 0; i < shapes.length; i++) for (let j = i + 1; j < shapes.length; j++) {
  const A = bbox(shapes[i]), B = bbox(shapes[j]);
  if (overlap(A, B) && !inside(A, B) && !inside(B, A)) issues.push(`boxes overlap: ${label(shapes[i])} and ${label(shapes[j])}`);
}
const free = els.filter(e => e.type === 'text' && !e.containerId);
for (const t of free) {
  const sz = textSize(t.text, t.fontSize || 20);
  const T = { x: t.textAlign === 'center' ? t.x + t.width / 2 - sz.width / 2 : t.x, y: t.y, w: sz.width, h: sz.height };
  for (const s of shapes) { const S = bbox(s); if (overlap(T, S) && !inside(S, T) && !inside(T, S)) { issues.push(`loose text ${JSON.stringify(t.text.split('\n')[0])} overlaps ${label(s)}`); break; } }
}
const arrows = els.filter(e => e.type === 'arrow');
for (const a of arrows) {
  const [mx, my] = arrowLabelCenter(a);
  if (!(a.boundElements || []).some(b => b.type === 'text')) {
    const near = free.find(t => Math.abs(t.x + (t.width || 0) / 2 - mx) < 90 && Math.abs(t.y + (t.height || 0) / 2 - my) < 40 && t.text.length < 40);
    if (near) issues.push(`arrow label not bound to its arrow: ${JSON.stringify(near.text.split('\n')[0])}`);
  }
}
function segs(a) { const p = absPoints(a); const s = []; for (let i = 1; i < p.length; i++) s.push([p[i - 1], p[i]]); return s; }
function cross(p, q, r, s) {
  const d = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  const d1 = d(r, s, p), d2 = d(r, s, q), d3 = d(p, q, r), d4 = d(p, q, s);
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0));
}
let crossings = 0;
for (let i = 0; i < arrows.length; i++) for (let j = i + 1; j < arrows.length; j++)
  for (const [p, q] of segs(arrows[i])) for (const [r, s] of segs(arrows[j])) if (cross(p, q, r, s)) crossings++;
if (crossings) issues.push(`${crossings} arrow crossing(s)`);
for (const a of arrows) {
  const ends = [a.startBinding && a.startBinding.elementId, a.endBinding && a.endBinding.elementId];
  for (const s of shapes) {
    if (ends.includes(s.id)) continue;
    const S = bbox(s);
    const hit = segs(a).some(([p, q]) => {
      for (let k = 1; k < 20; k++) { const x = p[0] + (q[0] - p[0]) * k / 20, y = p[1] + (q[1] - p[1]) * k / 20; if (x > S.x + 2 && x < S.x + S.w - 2 && y > S.y + 2 && y < S.y + S.h - 2) return true; }
      return false;
    });
    const containsEnd = ends.some(id => id && byId[id] && inside(bbox(byId[id]), S));
    if (hit && !containsEnd) { issues.push(`arrow passes through ${label(s)}`); break; }
  }
}
const sizes = new Set(els.filter(e => e.type === 'text').map(e => e.fontSize));
const colors = new Set(els.filter(e => e.type !== 'text').map(e => e.strokeColor));

console.log(JSON.stringify({
  png: outPng, svg: outSvg, canvas: `${W}x${H}`, scale: Number(scale.toFixed(2)),
  elements: els.length, fontSizes: [...sizes].sort((a, b) => a - b), strokeColors: [...colors],
  issues
}, null, 2));
