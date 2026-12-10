/**
 * Shared helpers for the excalidraw-diagram scripts: reading/writing the
 * Obsidian Excalidraw .md wrapper, text measurement, and the palette.
 */
const fs = require('fs');
const LZString = require('./lz-string.js');

// Helvetica/Arial advance widths per 1px of font size (measured in Chrome).
// Excalidraw fontFamily 2 is Helvetica; Windows draws it with Arial, same metrics.
const CHAR_W = {"0":0.56,"1":0.56,"2":0.56,"3":0.56,"4":0.56,"5":0.56,"6":0.56,"7":0.56,"8":0.56,"9":0.56," ":0.28,"!":0.28,"\"":0.35,"#":0.56,"$":0.56,"%":0.89,"&":0.67,"'":0.19,"(":0.33,")":0.33,"*":0.39,"+":0.58,",":0.28,"-":0.33,".":0.28,"/":0.28,":":0.28,";":0.28,"<":0.58,"=":0.58,">":0.58,"?":0.56,"@":1.02,"A":0.67,"B":0.67,"C":0.72,"D":0.72,"E":0.67,"F":0.61,"G":0.78,"H":0.72,"I":0.28,"J":0.5,"K":0.67,"L":0.56,"M":0.83,"N":0.72,"O":0.78,"P":0.67,"Q":0.78,"R":0.72,"S":0.67,"T":0.61,"U":0.72,"V":0.67,"W":0.94,"X":0.67,"Y":0.67,"Z":0.61,"[":0.28,"\\":0.28,"]":0.28,"^":0.47,"_":0.56,"`":0.33,"a":0.56,"b":0.56,"c":0.5,"d":0.56,"e":0.56,"f":0.28,"g":0.56,"h":0.56,"i":0.22,"j":0.22,"k":0.5,"l":0.22,"m":0.83,"n":0.56,"o":0.56,"p":0.56,"q":0.56,"r":0.33,"s":0.5,"t":0.28,"u":0.56,"v":0.5,"w":0.72,"x":0.5,"y":0.5,"z":0.5,"{":0.33,"|":0.26,"}":0.33,"~":0.58};
const LINE_HEIGHT = 1.25;

function lineWidth(line, fontSize) {
  let w = 0;
  for (const ch of line) w += (CHAR_W[ch] !== undefined ? CHAR_W[ch] : 0.6);
  return w * fontSize;
}
function textSize(text, fontSize) {
  const lines = String(text).split('\n');
  return {
    width: Math.ceil(Math.max(...lines.map(l => lineWidth(l, fontSize)))),
    height: Math.ceil(lines.length * fontSize * LINE_HEIGHT),
    lines: lines.length
  };
}

// Small fixed palette. Every color in a drawing comes from here.
const PALETTE = {
  default: { stroke: '#1e1e1e', fill: '#ffffff' },
  blue:    { stroke: '#1971c2', fill: '#e7f5ff' },
  green:   { stroke: '#2f9e44', fill: '#ebfbee' },
  orange:  { stroke: '#e8590c', fill: '#fff4e6' },
  red:     { stroke: '#e03131', fill: '#fff5f5' },
  gray:    { stroke: '#868e96', fill: '#f8f9fa' }
};
const TEXT_GRAY = '#495057';

// One font size per level.
const FONT = { title: 28, subtitle: 18, section: 20, node: 18, note: 15, edge: 15, caption: 15 };

function readDrawing(mdPath) {
  const content = fs.readFileSync(mdPath, 'utf8');
  const match = content.match(/```compressed-json\r?\n([\s\S]*?)\r?\n```/);
  if (match) {
    const json = LZString.decompressFromBase64(match[1].replace(/\s/g, ''));
    if (!json) throw new Error('Decompression failed: ' + mdPath);
    return { content, data: JSON.parse(json) };
  }
  const plain = content.match(/```json\r?\n([\s\S]*?)\r?\n```/);
  if (plain) return { content, data: JSON.parse(plain[1]) };
  return { content, data: null };
}

module.exports = { CHAR_W, LINE_HEIGHT, lineWidth, textSize, PALETTE, TEXT_GRAY, FONT, readDrawing, LZString };
