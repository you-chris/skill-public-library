# Diagram spec format

`build_diagram.js` takes one JSON spec and an output `.md` path. It does layout, IDs, Excalidraw's schema, compression and the Obsidian wrapper. Examples: `examples/review-chain.json` (one figure, three panels) and `examples/ticket-flow.json` (three stacked bands, a decision loop). A `personal-examples/` folder, when present, holds the owner's own past drawings, including a five-figure one with stacked panel columns and cross-panel arrows.

## Shapes of a spec

**Flat** (one flow, no panels):
```json
{ "direction": "vertical",
  "nodes": [ { "id": "a", "label": "Check-in" }, { "id": "b", "label": "Any\nissues?", "shape": "diamond" } ],
  "edges": [ { "from": "a", "to": "b" } ] }
```
Rows come from longest-path ranking; nodes in a rank are ordered to cut crossings and centered.

**Figures and panels** (the usual shape for anything bigger):
```json
{ "replace": true,
  "width": 2400,
  "figures": [ {
    "title": "How a skill and its folder travel",
    "subtitle": "What the colors mean, in one line.",
    "layout": [ ["chain"], ["revoke", "curated"] ],
    "panels": [ { "id": "chain", "title": "THE CHAIN", "nodes": [ ... ], "edges": [ ... ], "text": "Short note under the grid." } ],
    "edges": [ ... ],
    "caption": "Optional line under the figure."
  } ] }
```

## Top level

- `replace`: `true` to redraw an existing file (keeps its header). Without it an existing drawing is extended below its content.
- `width`: minimum figure width. All figures in a file get the width of the widest one, so they line up.
- `nodeGap` / `layerGap`: default gaps between boxes (40 / 60). `nodeTextWidth`: default wrap width for labels (250).
- `labelExistingEdges` (extend mode): `[{ "from": "<label>", "to": "<label>", "label": "no" }]` binds a label to an arrow already in the file.

## Figures

- `title`, `subtitle`, `caption`.
- `layout`: rows of columns. A column is a panel id, or a list of ids stacked top to bottom: `[["browser", "server", ["skills", "tools"]]]`. Columns stretch to fill the width; panels in a row share one height. Without `layout`, panels stack one per row.
- `alignRows`: `true` gives side-by-side panels the same row heights, so a three-column comparison reads straight across.
- `panelGap`: gap between panels (40). Widen it when several arrows run through a gap.
- `edges`: arrows between nodes in different panels.

## Panels

- `id`, `title`, `color` (palette name, tints the panel), `border: false` for no frame.
- `nodes`, `edges`, `direction` (for ranked layout).
- `nodeWidth`: fixed box width for the panel. `nodeTextWidth`: wrap width. `rowGap`, `colGap`.
- `text` + `textWidth`: a text block under the grid (or the whole panel, for a sources or notes panel).

## Nodes

- `id`, `label` (plain text; `\n` for line breaks; lines only slightly over the wrap width are kept as written).
- `row`, `col`: grid position. Give every node in a panel a `row` to place them by hand; otherwise they are ranked. `colspan` for a wide box.
- `shape`: `rectangle` (default), `diamond`, `ellipse`.
- `color`: `default`, `blue`, `green`, `orange`, `red`, `gray`. `dashed: true` for a dashed outline.
- `note`: small gray text under the box (reserved in the row height). `textWidth`: per-node wrap width.

## Edges

- `from`, `to`: node ids (or, in extend mode, an existing box's exact label).
- `label`: short, bound to the arrow. Labels on a fan-out (2+ labeled arrows from one box) sit on each arrow's last leg so they don't share a line; set `labelPos: "middle"` or `"end"` to override.
- `color`, `dashed`, `both` (arrowheads at both ends).
- Routing (orthogonal; default: down to a lower row, sideways in the same row, a loop on the right for an arrow to a row above):
  - `side: "across"`: leave from the side and turn once; across panels the vertical leg runs in the gap before the target panel.
  - `side: "up"`: leave from the top, climb, then turn into the target (a loop back to an earlier step).
  - `side: "right" | "left" | "below"`: a loop outside the boxes on that side.
  - `lane`: pixel offset of the turning leg, to separate arrows sharing a gap.
  - `fromY` / `toY`: where on the box side the arrow attaches (0 = top, 1 = bottom), to keep two arrows from meeting at one point.
  - `back: true`: treat as a back edge in ranking.
