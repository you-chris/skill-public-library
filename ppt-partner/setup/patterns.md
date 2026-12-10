# Slide patterns

The layout library every deck builds from, whatever the style preset or look. Each pattern is a real slide from one of the sample decks: copy it with `tools/slide_copy.py`, run `drop_footer(slide)`, swap every word and every non-icon picture, and on a different look run `restyle(slide, theme_palette(prs))` so it takes the look's colors and fonts. Balanced copies these closely. Minimal text and Text-heavy have their own layout styles (described in their preset files) and borrow structure from here when it helps. These are starting points, not molds: change the layout when the content needs it.

**These examples show layouts, icons, designs and drawing. They never lend their brand.** Names, institutions, projects, people and numbers on them are made up; none of it goes on the user's slides (`KIT.md`, "Whose brand"). Hidden slides are never a reference.

**The user's own decks come first**: `my-examples/` (their best slides), then `accepted/` and `past-decks/`. Look at them (`tools/library.py` makes one contact sheet per deck) before reaching for this table: a slide that does the same job, a visual device, an image or figure, a background, or a way of showing a point can all come from there, whatever the topic. This table is the fallback, and the user's library grows from there.

Inventory a slide before copying it (`deck_guard.py inventory <deck> --slide N`) to see its shape names. Paths are under `examples/`.

## Draw it out
The sample style is balanced, but when a slide explains how something works, he draws it instead of writing it. These are the best examples of that; reach for them first whenever a slide is about a process, a path, a pipeline, a system or a plan. You can also draw from scratch with the helpers in `tools/slide_helpers.py` (`actor`, `arrow`, `num`, `window`, `placeholder_lines`, `meter`, laid out with `cols`/`rows`): a drawing built on a clean grid beats a copied card layout with the words swapped.

| Pattern | Copy from | Use it for |
|---|---|---|
| A study design drawn literally, read top to bottom: step 1 in a band, two side-by-side "worlds" with agent icons and solid vs. dashed lines between them, step 3 in a band | `meetings/2026-10-26 Director Update`, slide 4 | Experiments, comparisons, any "same agents, different rules" design |
| Two actors and the problem between them, with the question underneath | Director Update, slide 3 | A dispute, a negotiation, a hand-off between two parties |
| Where time goes as bars, with a status pill per row | Director Update, slide 1 | Status across projects, a since-last-time update, a short update to leadership |
| What it is (icon + one line) above a dated timeline | Director Update, slide 2 | A product or project status |
| The whole story as numbered icon tiles | `meetings/2026-10-21 Tenant Help Chat Update`, slide 1 | An overview or agenda that is itself a picture |
| Mock app with numbered callouts beside it | Tenant Help Chat Update, slide 2 | How an existing tool works, step by step |
| Ranked bars with the counts on them | Tenant Help Chat Update, slide 3 | What people asked, chose or did, from real data |
| A staircase of levels on an axis | Tenant Help Chat Update, slide 4 | Options from least to most (automation, effort, risk), with the proposal marked |
| One person's path: numbered icons with arrows, outcomes underneath | Tenant Help Chat Update, slide 5 | A user journey, from first touch to result |
| A mock message screen, plus what every message carries | Tenant Help Chat Update, slide 6 | Showing real output and the rules behind it |
| Who-does-what flow plus numbered steps to approval | Tenant Help Chat Update, slide 8 | Safety, review or governance, as a picture |
| Pilot then trial, with person icons for scale | Tenant Help Chat Update, slide 9 | A study or rollout plan |
| A whole multi-stage process on one page: numbered stages, gates between them, an icon drawing per stage | `figures/2026-10-28 Ship Run Pipeline (tall)` and `(wide)` | A pipeline, a method, an end-to-end workflow on a single slide or handout |

## Other patterns
| Pattern | Copy from | Use it for |
|---|---|---|
| Title, mint band + line graphic | `meetings/2026-09-23 CANOPY Kickoff Deck`, slide 1 | Most decks on the kit's own look (a template uses its own title slide) |
| Title, dark navy with a hero image | `talks/2026-10-08 Research Workflow Talk`, slides 1-2 | Talks that open with a picture |
| Navy stat tiles + two cards | Kickoff, slide 3 | Two to four headline numbers |
| Stat bars beside a picture | Kickoff, slide 4 | Numbers that explain a problem |
| `01`-`04` cards with an icon | Kickoff, slides 5 and 10 | Four parallel points |
| Numbered tiles with arrows and pills | Research Workflow, slide 3 | Steps, an agenda, a process |
| Timeline with milestones | Kickoff, slide 12 | Dates and deadlines |
| Numbered action rows | Kickoff, slide 13 | Asks and to-dos |
| "What you get / still yours" two panels | Research Workflow, slide 11 | Offers, scope, trade-offs, a list that needs sentences |
| Mock-ups of real output, side by side | Research Workflow, slides 14-16 | Showing what a tool does |
| Use cases as small product mock-ups | `figures/2026-09-29 Grove Platform Figure` | Use-case and architecture figures |
| Questions for the room as icon cards | Tenant Help Chat Update, slide 10 | A discussion slide that ends a meeting |

## The kit's own look, in detail
When the look is `chris`, keep these; on a template the restyle maps them to its theme.
- **Palette:** navy `#152C6F` (titles, tiles, numbered squares), mint `#EEF6F4` and pale blue `#EAF1F8` cards, gray `#5B6770` body text, teal `#467886` small labels, mint `#98C6BC` as an accent number. Aptos throughout.
- **Every content slide:** a 30 pt navy title that states the point and a 16 pt gray subtitle line under it. No logo or footer, unless the user set their own `footer` image in `settings.json` (`layouts.footer` draws it).
- **Small all-caps teal labels** over a group of cards, and often a one-line takeaway band in mint at the top or bottom.
- **Stat tiles:** a 54 pt white number and one line under it. **Cards:** a bold navy label plus one short gray line.
- **Icons:** navy Lucide line icons; one consistent icon for every agent (`icons/agents/agent-robot.png`).
