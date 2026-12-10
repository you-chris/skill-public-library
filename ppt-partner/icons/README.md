# Icons

Usually one icon style per deck. Licenses for each set are in `../LICENSES.md`.

## `lucide/` (default: any concept, any color, any computer)
The full [Lucide](https://lucide.dev) set, v1.49.0 from the `lucide-static` npm package: 2,121 SVG line icons in `svg/`, ISC license (`LICENSE`), so no attribution needed. Best for software and architecture figures: `bot`, `database`, `server`, `workflow`, `network`, `cloud`, `git-branch`, `brain-circuit`, `shield-check`, `folder-sync`.
- `lucide("bot", "152C6F")` in `tools/slide_helpers.py` returns a PNG in that color; `stroke=1.5` gives a lighter line.
- `icon(s, cx, cy, d, "bot", circle_color, icon_color)` puts one in a colored circle.
- `find_lucide("database")` lists names by keyword using `tags.json`; or browse lucide.dev.
- To update the set, re-download `lucide-static` from npm and replace `svg/`, `tags.json` and `LICENSE`.

Rendered PNGs are cached in the workspace's `.cache/icons/` (safe to delete).

## Segoe MDL2 glyphs (Windows only)
`glyph("E99A", color)` draws an icon from Segoe MDL2 Assets, a font built into Windows (codes at learn.microsoft.com, "Segoe MDL2 Assets icons"), and `icon()` accepts a 4-hex code too. It fails on a Mac or in a Linux sandbox, so prefer Lucide in anything shared.

## `logos/`
Company and standards logos for partner and ecosystem slides: Dexcom, Oura, Fitbit, Samsung, Welldoc, FDA, Epic + FHIR, Discord, Claude, Canvas, ChatGPT, Postgres (white, for dark backgrounds). Use them only to name the company or product, at their own proportions and colors.

## `agents/`
`agent-robot.png` is the outline robot Chris uses for every AI agent, so agents look the same across a deck. `actor(s, cx, cy, d, "agent")` in `tools/slide_helpers.py` draws it in a circle.
