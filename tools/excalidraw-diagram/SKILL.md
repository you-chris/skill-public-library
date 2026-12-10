---
name: excalidraw-diagram
description: Generate, extend or redraw a flowchart/process diagram as a native, editable Excalidraw drawing inside an Obsidian vault (.md file with an embedded compressed-json Excalidraw block). Use this whenever the user wants to diagram, map out, flowchart, or visually lay out a process, pipeline, decision tree, architecture or comparison AND mentions Obsidian or Excalidraw specifically, or is clearly working inside their vault. Also trigger when the user asks to add to, extend, update, clean up or redraw an existing Excalidraw diagram/canvas file. Do not use this for diagrams meant to live outside Obsidian (e.g. mermaid in a README, a rendered SVG, a PowerPoint) — those don't need this skill.
model: sonnet
---

# Excalidraw diagram builder (Obsidian)

Obsidian's Excalidraw plugin stores each drawing as a `.md` file: frontmatter and a text-elements list on top, the drawing as LZString-compressed JSON in a ` ```compressed-json ` block. You never hand-write that block. You write a JSON spec; `scripts/build_diagram.js` lays it out and writes the file; `scripts/render_diagram.js` turns the file into a PNG that you look at before telling anyone it is done.

Hand-built drawings tend to come out hard to read and messy. The rules below exist to stop that. A drawing is not finished until you have looked at its PNG.

## What a clean drawing looks like (the builder enforces most of this)

- **Grid.** Every box in a panel is the same width, every box in a row the same height, fixed gaps. Ellipses and diamonds keep their natural size, centered in their cell.
- **Real line breaks.** Write labels with `\n` where lines should break: a title line, then one or two detail lines. Never use " / " as a line break. One font size per level: title 28, subtitle 18, panel title 20, box 18, notes and arrow labels 15.
- **Arrow labels bound to their arrows** (they move with the arrow in Obsidian) and short: one to four words.
- **Orthogonal arrows, few crossings.** Down to the next row, sideways within a row, loops outside the boxes. Place boxes so arrows don't cross; the render step counts crossings.
- **Small palette with a meaning.** `default` (black on white), `blue`, `green`, `orange`, `red`, `gray` (add `dashed` for "not there / later"). If colors carry meaning, say what in the subtitle. No other colors.
- **Simple over complete.** About 6 to 12 boxes per flow. Long reference text (sources, code paths) goes in a text panel, not in boxes.

## Split dense diagrams

If a drawing needs more than about 12 boxes in one flow, more than about 15 arrows, or arrows that cross several panels, split it into two simple ones: two files, or two `figures` stacked in one file, each with its own title (for example "the flow" and "what each part reads").

## Workflow

1. **Find the file.** If you don't have the vault in this session, ask for access. Decide: new file, extend a drawing, or redraw one. Back up any existing file to your scratchpad before writing it.
2. **Write the spec.** Read `references/spec-format.md` first. You write the JSON from the plain-language description; never ask the user for JSON. Ask only if the structure itself is unclear (sequence vs parallel). Worked examples are in `examples/`. If a `personal-examples/` folder exists, those are the owner's own past drawings; use them for style, never copy their content into other drawings.
   - **Redrawing a messy drawing:** draft a spec from it instead of retyping labels, then simplify by hand (rows and columns, shorter labels, loose text into panel text) and check facts against current notes:
     ```bash
     node ~/.claude/skills/excalidraw-diagram/scripts/spec_from_drawing.js "<file.md>" > draft.json
     ```
3. **Build.** A redraw sets `"replace": true` in the spec; without it an existing drawing is extended below its content.
   ```bash
   node ~/.claude/skills/excalidraw-diagram/scripts/build_diagram.js <spec.json> "<vault path>/Folder/Diagram.md"
   ```
4. **Render, then look at the PNG.**
   ```bash
   node ~/.claude/skills/excalidraw-diagram/scripts/render_diagram.js "<file.md>" "<scratchpad>/diagram.png"
   ```
   It draws the elements to SVG, screenshots them with headless Chrome (no network), and prints a lint report: text overflowing a box, overlapping boxes, loose text on a box, unbound arrow labels, arrow crossings, arrows through boxes. Then Read the PNG. For a tall drawing, crop it into parts and look at each; a downscaled whole page hides problems.
5. **Fix and repeat** until the lint report is empty (or only crossings you judged unavoidable) and the PNG reads cleanly. Usual fixes: move a box, shorten a label, add `\n`, route a loop with `side`, separate arrows in a shared gap with `lane`, split the figure.
6. **Check the content** with `scripts/inspect_diagram.js "<file.md>"`: every box, label (line breaks shown as `\n`) and arrow.
7. **Report only now:** send the PNG (SendUserFile), link the file as `file:///`, say where the backup is, and name anything whose meaning you changed.

## Scripts

- `build_diagram.js`: spec to Obsidian Excalidraw `.md` (create, replace, or extend).
- `render_diagram.js`: `.md` to PNG + SVG, plus the lint report. Needs Chrome at its usual install path.
- `spec_from_drawing.js`: existing drawing to a draft spec, for redraws.
- `inspect_diagram.js`: text dump of a drawing.
- `common.js`: text metrics (Helvetica, matching what Obsidian draws), palette, font sizes.
