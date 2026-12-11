---
name: arch-diagram
description: Draw an architecture diagram (the parts of a system as icon nodes in tagged containers, with numbered arrows telling the run), a system-and-flow picture, or an agent pipeline, from one spec file and get three matching outputs - a live HTML page (click any box for its detail, step through the stages), a PNG, and an editable PowerPoint slide. Stages run left to right; subagents, scripts and the person drop down from the stage that calls them; loops go back to where the work returns; pills mark what needs building, what is undecided and what comes later. The architecture layout is placed by hand with arrow ends that snap to their parts; the others are computed. A checker fails on overlaps, arrows through parts, colliding labels, labels that don't fit, long labels and missing icons before anything is shown. Trigger: /arch-diagram, "architecture diagram", "draw the pipeline", "diagram the agents", "draw how this works start to finish", "flow diagram for the skill", "make this a diagram I can put in slides".
---

# arch-diagram

One spec in, three outputs out: `<name>.html` (live), `<name>.png` and `<name>.pptx` (native shapes, editable), all from the same computed layout.

Three layouts:
- **architecture** (`"layout": "architecture"`, the default for a system's architecture): looks like a real architecture diagram, not a slide. The parts are the nodes (an icon and a name, each sized to what it is: the main agent big, a script small, a store as a cylinder, a chat as a bubble), grouped in containers whose coloured tags say where they run. The story rides on the arrows: plain words with an example ("it asks only what's missing, e.g. 'how are people paid?'") and the step numbers sitting on the line. The stages live in the side step list, not as boxes. Placement is by hand, so the diagram can be uneven and scattered where that reads better.
- **system** (`"layout": "system"`): architecture and flow on one page. Stages run left to right; inside each, rows name what does the work (the skill, a subagent, a script, the person) and a "You get" line names what it hands back. A band above holds people and outside systems, a band below holds files, and a last band shows the runtime: the platform parts each row runs on, coloured to match. A step list sits on the side; clicking a step lights its parts. Use it to show what a skill needs and how a run goes.
- **pipeline** (no `layout` key): stages across, helpers dropping down in typed rows, on a 13.33 x 7.5 in slide. Use it for a plain run order with few moving parts.

If `personal.md` exists in this skill's folder, read it first: it holds the owner's own paths and style notes. Read `LESSONS.md` before writing a spec.

## Commands

`<skill folder>` is the folder this `SKILL.md` is in. Use the full literal path, not `~` or `$HOME`.

```
python "<skill folder>/bin/archdiag.py" check <spec.json>
python "<skill folder>/bin/archdiag.py" build <spec.json> [--only html,png,pptx] [--no-render]
python "<skill folder>/bin/archdiag.py" trace <spec.json>
```

- `trace` prints each requirement from the spec's `requirements` list next to the boxes that draw it, and fails on a requirement no box draws (unless marked left out with a reason). `check` and `build` run the same trace.

- `build` runs the check first and writes nothing if it fails. Outputs land next to the spec.
- The PNG is a headless Edge or Chrome screenshot of the HTML. The PPTX is also rendered to `<name>-renders/slide-1.png` through PowerPoint (Windows only; `--no-render` skips it).
- Needs `pip install -r requirements.txt` (Pillow, python-pptx, PyMuPDF). Icons are Lucide SVGs: a small set ships in `icons/`; point `icons_dir` in `personal-config.json` at a full Lucide `svg/` folder for all of them. Copy `config.example.json` to `personal-config.json` to change the browser, icons or colours.

## Steps

1. **Get the content first, then draw.** The diagram must map 1:1 to a written plan (a requirements doc, design page or SKILL.md). List its stages in order and, for each, who does the work: the main agent, a subagent, a script, or the person. If there is no written plan, write the stage list in chat and get a yes before drawing.
2. **Copy the source's requirements into the spec.** List every requirement, decision, constraint and platform need from the source as `requirements` (`{"id", "text"}`, short), and set `source` to the document's path. Give every box and row a `req` naming what it draws, or `src` for anything traced elsewhere. Anything left out on purpose gets `"drawn": false` and a `why`.
3. **Write the spec** next to the document it illustrates (format below). Labels are 2-5 plain words saying what it does, sentence case; script and file names and the full explanation go in `detail`, which the HTML shows on click.
4. **Check**, and fix every FAIL by shortening the label, not by shrinking type. The checker's line breaks are the ones every output uses, so a clean check means nothing overflows.
5. **Build all three**, then Read the PNG and the PPTX render and look: arrows land on boxes, loops go back to the right stage, nothing crowds, the legend matches what is used. Fix the spec and rebuild until it is clean.
6. **Check it against the source, cold.** A clean `trace` proves every listed requirement has a box, not that the boxes say the right thing. Hand the source document and the spec to a fresh subagent that hasn't seen the conversation (never one you briefed with your own reading), and ask for three lists: MISSING (in the source, not in the diagram), ADDED (claims the source doesn't support: invented script names, statuses, issue numbers), WRONG (contradicts the source: order, who does what, who passes what to whom). Fix each item, or say why it stays, then rerun from step 4. Do this every time, including after edits the user asked for.
7. **Hand over** the three files as links, one line on accuracy ("traces all N requirements; cold check found X, fixed"), and what each pill means for this diagram (what needs building, what is undecided).
8. **Keep the good ones.** When the user accepts a diagram, copy its spec (and PNG) into `personal-examples/` as the reference for the next one, and add a line to `LESSONS.md` for anything that cost a round: a label rule, a layout limit, a check that would have caught it. Next time, read both before drawing.

## Spec format: architecture

JSON. `examples/support-bot.json` is a complete small one. Coordinates are px on a `canvas` (`{"w", "h"}`).

- **groups** (containers): `{"id", "label", "x", "y", "w", "h", "color"}`, optional `dashed`, `small` (smaller tag, for a container inside another), `status`, `tag: "bottom"` (tag on the bottom edge, when arrows come in from above) and `tag_x` (tag offset from the left edge). A container may hold another; two may not partly overlap.
- **nodes** (the parts): `{"id", "label", "x", "y", "icon", "shape", "color", "sub", "status", "detail", "req"}`. `shape` is `tile` (default: icon above a centred name, with a shadow), `circle` (a person or an outside system), `chat` (a speech bubble), `window` (an app panel with a sketch of a document), `docs` (a stack of pages), `store` (a cylinder). `sub` is one or two small lines. `big: true` for the main part. `fill: "tint"` gives a light fill in its colour. Width and height come from the text unless `w`/`h` are given (the check fails if they're too small).
- **edges** (arrows): `{"from", "to", "path", "steps", "label", "color", "dash", "req"}`. `path` is right-angle points; with `from`/`to` set, the first and last points slide onto that part's edge, so they only need to be roughly right. `steps` puts numbers on the line (middle of the longest segment, or at `num`). `label` may have `\n` for a second line; it finds a clear spot by the numbers, or goes exactly at `at` (with `anchor`). Use orange and `dash` for something that comes back later; purple for reading and writing files.
- **steps**: the side list, `{"icon", "label", "text", "req"}`. Each step should appear as a number on at least one arrow.
- **colors**: navy, blue, teal, purple, grey, muted, orange, red.

How to place: sketch the containers first (who and where: the person, the platform, sandboxes, files, outside), then put the main part big in the middle and the parts it calls around it, sized by importance. Leave about 60 px between containers for arrows and their labels. Then route arrows with as few bends as possible and run `check`; it names each clash with the part or label involved.

The check fails on text that doesn't fit, parts that overlap or straddle a container's edge, tags that hit parts, diagonal arrows, arrows through parts or tags, numbers on parts, and labels on parts or with no clear spot; it warns on labels crossed by an arrow or sitting on a container's border, arrow ends that touch nothing, and steps on no arrow. Fix every warning before showing. `trace` counts a `req` on a part, an arrow or a step.

## Spec format: pipeline

JSON. `examples/ticket-triage.json` is a complete one.

```json
{
  "title": "Support ticket triage agent",
  "sentence": "One line under the title: what the reader should take away.",
  "stage_label": "Triage agent",
  "rows": [
    {"id": "sub", "label": "Subagents", "legend": "Subagent"},
    {"id": "script", "label": "Scripts"},
    {"id": "you", "label": "You", "legend": "A person"},
    {"id": "later", "label": "Later"}
  ],
  "stages": [
    {"id": "s1", "label": "Read", "icon": "mail", "sub": "New ticket arrives", "req": "R1", "detail": "...",
     "nodes": [
       {"row": "sub", "label": "Attachment reader", "icon": "file-search", "detail": "...",
        "status": "build", "loop": "Until both agree"}
     ]}
  ],
  "links": [{"from": "s4", "dash": true}]
}
```

- **rows**: up to 4, top to bottom. `id` is also the kind unless `kind` is given: `sub` (mint), `script` (light blue), `you` (white, navy border), `later` (dashed grey).
- **stages**: 2 to 8, left to right. `sub` is one or two short lines; `req` names the requirement it covers (shown on click).
- **nodes**: at most one per row per stage. `status`: `build` (orange pill), `decide` (red pill), `later` (dashed); none means it works today. `loop` draws an orange arrow back to the stage and a one-line note; the label must then fit on one line.
- **links**: `dash` makes the arrow out of that stage dashed (a wait, such as "weeks later").
- **icons**: a Lucide name (`file-search`, `shield-check`). The check fails on a name that isn't in the icon folder.

## Spec format: system

JSON. `examples/release-review.json` is a complete one.

- **stages**: 2 to 7, left to right. Each has `label`, `icon`, `steps` (numbers from the side list it covers), `items` (up to 6), optional `get` ("You get: ..."), `loop` (orange "↻" note) and `detail` (shown on click).
- **items**: `{"icon", "label", "kind", "status", "detail"}`. `kind` is `skill`, `sub`, `script` or `you`; `status` is `build`, `decide` or `later`. Labels are 2 to 4 plain words saying what it does ("Read each file"); script and file names go in `detail`, not the label.
- **top** and **files**: boxes with `label`, `icon`, `sub` (one small line), `span` (first and last stage they sit over), optional `status`, `steps`, `detail`. In `top`, `kind: "you"` gets a navy border, anything else grey (outside systems).
- **links**: `{"from", "to", "label", "steps", "style"}` between any two boxes. Arrows route themselves: straight where the boxes overlap, one elbow otherwise, each elbow at its own height. `style: "loop"` is dashed orange (a revision loop). Keep links few: stage-to-stage arrows are drawn already.
- **runtime** (preferred over the older `needs`): the platform parts things run on, `{"icon", "label", "kind", "status", "steps", "lines", "detail"}`. `kind` uses the item kinds plus `file`, so each card has the colour of the stage rows that run on it; `steps` puts badges on it, so a reader sees when each part (a side panel, a sandbox) is in use. Up to two `lines`. More than five cards wrap to two rows. Set `legend_title` and `legend` names to say "colour = where it runs". `needs` (`{"icon", "label", "status", "note"}`) still works for a plain checklist.
- **steps**: the side list, `{"icon", "label", "text"}`, at most 12.
- **bands**: optional names for the four bands, one or two lines each.

The check fails on text that doesn't fit its box or row, unknown kinds, spans and icons, and arrows that run through a box; it warns on crossings and tight arrow labels. Fix every warning before showing: rename, shorten, change a `span`, or drop a link.

## Limits

The architecture layout doesn't place things itself: positions come from the spec, and the checker is what keeps them clean. The pipeline and system layouts don't draw branching graphs or free-form boxes. In the system layout, top and file boxes sit over whole stage columns, and stages should share one size of task; split a large system into an overview plus a zoomed diagram per stage. The PNG needs Edge or Chrome; the PPTX render needs PowerPoint on Windows.

Arrow and playback ideas come from konraddzbik/architecture-diagram-skill (MIT); the architecture layout follows the look of hand-drawn architecture diagrams (SSW People, the AWS load-testing reference, Figma's multiplayer post); the system layout's zones, name-plus-subline boxes and summary strip come from Cocoon-AI/architecture-diagram-generator. Icons are Lucide (ISC, `icons/LICENSE`).
