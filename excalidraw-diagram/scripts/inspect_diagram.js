#!/usr/bin/env node
/**
 * Decompress and summarize an Obsidian Excalidraw (.md) file for verification/debugging.
 *
 * Usage:
 *   node inspect_diagram.js <file.md>
 */
const fs = require('fs');
const LZString = require('./lz-string.js');

const filePath = process.argv[2];
if (!filePath) {
  console.error('Usage: node inspect_diagram.js <file.md>');
  process.exit(1);
}

const content = fs.readFileSync(filePath, 'utf8');
const match = content.match(/```compressed-json\n([\s\S]*?)\n```/);
if (!match) {
  console.error('No compressed-json block found in file.');
  process.exit(1);
}

const compressed = match[1].replace(/\n/g, '');
const decompressed = LZString.decompressFromBase64(compressed);
if (!decompressed) {
  console.error('Decompression failed -- file may be corrupt.');
  process.exit(1);
}

const data = JSON.parse(decompressed);
const els = data.elements.filter(e => !e.isDeleted);

console.log(`Total elements: ${els.length}`);
const byType = {};
els.forEach(e => byType[e.type] = (byType[e.type] || 0) + 1);
console.log('By type:', JSON.stringify(byType));
console.log('');

for (const el of els) {
  // Labels print with \n where the real line breaks are (not " / ", which read as part of the text).
  const shown = el.type === 'text' ? JSON.stringify(el.rawText || el.text) : '';
  const container = el.containerId && els.find(e => e.id === el.containerId);
  if (el.type === 'text' && container && container.type === 'arrow') {
    console.log(`[edge label, bound] ${shown} (arrow=${el.containerId})`);
  } else if (el.type === 'text' && el.containerId) {
    console.log(`[shape label] ${shown} (container=${el.containerId})`);
  } else if (el.type === 'text' && !el.containerId) {
    const kind = el.customData && el.customData.excalidrawDiagramSkill;
    const tag = kind === 'edgeLabel' ? 'edge label, LOOSE' : kind === 'note' ? 'node note' : kind || 'floating text';
    console.log(`[${tag}] ${shown}`);
  } else if (el.type === 'arrow') {
    console.log(`[arrow] ${el.startBinding ? el.startBinding.elementId : '?'} -> ${el.endBinding ? el.endBinding.elementId : '?'}`);
  } else {
    console.log(`[${el.type}] id=${el.id} x=${Math.round(el.x)} y=${Math.round(el.y)} w=${Math.round(el.width)} h=${Math.round(el.height)}`);
  }
}
