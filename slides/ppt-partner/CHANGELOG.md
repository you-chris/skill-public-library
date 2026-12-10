# Changelog

## 0.3.2 (2026-12-10)
- Example decks: the 0.3.1 swap missed some pictures. A university and center banner (also used as master art in seven decks), four company logos, two photographs and four product mascots were still real; each is now an invented image of the same size (made-up university and center, made-up company wordmarks, plain silhouettes, abstract badges). Every embedded image in the examples was checked. The photographs were 11 MB, so the decks are smaller too.
- `icons/logos/` is unchanged: those real logos are meant for naming a product on your own slides (see `LICENSES.md`).

## 0.3.1 (2026-12-07)
- Examples are now fully made up, text and images: a fictional city (Ashford), university (Lakemont), funder (Harbor Foundation), proposal (CANOPY, on urban heat and street trees), AI assistant (Grove), study (Tenant Help Chat) and people replace every real project, person, place, idea and number. Real logos, proposal icons and photos were swapped for Lucide icons; demo videos replaced with placeholders; the dense architecture figure was dropped. Files renamed to match (CANOPY Kickoff Deck, CANOPY Team Meeting, CANOPY Working Session, Tenant Help Chat Update, Grove Platform Figure, Ship Run Pipeline); setup and tools point at the new names. Older entries below use the old names.
- MIT license (`LICENSE`); `LICENSES.md` updated.

## 0.3.0 (2026-12-04)
- Renamed from deck-kit to ppt-partner everywhere: the skill name (`/ppt-partner`), the install folder (`~/.claude/skills/ppt-partner/`), "set up ppt-partner", the pointer file (`~/.ppt-partner.json`) and the default workspace (`Documents/ppt-partner`).
- Existing installs keep working: an old `~/.deck-kit.json` is copied to `~/.ppt-partner.json` the first time a tool runs, and the old `DECK_KIT_*` environment variables are still read.

## 0.2.0 (shared edition, 2026-10-28)
- For people outside the author's institution: no institutional templates, logos, footers or project marks ship with the kit, and logos, footers and hyperlinks were stripped from every example slide. The talk built on the institutional template was dropped.
- Your own brand: `--template` copies your templates into the workspace's `templates/` and makes them your default look; `--footer` adds your own name or logo image. With no template, the `chris` look is Chris's palette with no logos. KIT.md "Whose brand": examples lend layouts, never names or logos.
- Two setup modes: Quick (Chris's defaults plus your template, best slides and optional footer) and Full walkthrough.
- `my-examples/` in the workspace for your best slides, copied before Chris's examples; `library.py` indexes it.
- Pitches are text by default (`pitch: text`); wireframe images are optional. The setup style check is optional.
- Draw first: every pitch answers "what would I draw?" before picking a layout. New drawing helpers in `slide_helpers.py` (`actor`, `arrow`, `num`, `window`, `placeholder_lines`, `meter`, `cols`, `rows`), and a grid rule for alignment.
- New "draw it out" examples: the Tenant Help Chat Update (its 10 shown slides), a Director Update (5 slides, names and specifics blurred into a broad version), and the Ship Run Pipeline one-page figure (tall and wide).
- Writing: subtitles carry a fact, never a description of the layout; no title formulas; short labels on drawings. `header()` subtitles are no longer italic.
- Learning is automatic: the kit rewrites the user's `style.md` in place as it learns their taste, and says in one line what it noted.
- Fixes: `copy_slide` strips hyperlinks (`strip_links`); `render.py` no longer fails when an old render can't be deleted; `deck_guard.py lint` flags sibling cards whose edges almost line up.
- Hidden slides are never a reference; the library index marks them HIDDEN.
- Examples cleaned: speaker notes removed (short generic ones kept on the Director Update); names, emails and unpublished numbers swapped for realistic fake ones; Research Workflow slides with names baked into images removed (their native backup versions remain); the old Directors Weekly Update dropped; proposal team meeting slide 2 cut.
- `deck_guard.py scrub`: strips co-authoring history (editors' emails), SharePoint metadata, comment authors, thumbnails, extended properties and author fields from a deck, and sets its title; KIT.md runs it at every hand-over. All example decks scrubbed.

## 0.1.0 (unreleased)
- Started from a copy of Chris You's slide kit and reorganized it: `tools/`, `templates/`, `examples/` (talks, updates, figures), `icons/`, `setup/`, `extras/animation/`.
- Split the shared kit from each user's workspace (`~/.deck-kit.json`, `settings.json`, `style.md`, `working/`, `accepted/`, `archive/`).
- Backups capped per deck (`keep_backups`, default 3); snapshots of the user's own edits always kept.
- Revisions (in place or new file) and cleanup (ask, auto, never) are setup choices.
- Lucide is the default icon set; Segoe MDL2 glyphs are Windows-only. Icon cache moved to the workspace.
- Wireframes find a font on Windows, Mac or Linux.
- Animation moved to an opt-in extra with a shorter playbook.
- Removed personal paths and dependencies (vault, `SOUL.md`, `stop-slop`, `shift:safe-edits`); a short writing rule is built in, or users name their own guide.
- Deck logs replaced by short notes (brief, how we got here, final hand edits); lessons that generalize moved into `KIT.md`.
- `setup/workspace-starter/` ships the empty workspace folders and default settings.
- Added institutional logo lockups and a template version (both since removed from the shared edition).
- `tools/writing.md`: the default writing rule; a user's own humanizer skill (e.g. `stop-slop`) takes over when set.
- Restored instructions the first generic pass had dropped (see commit message).
- Token savers: `contact_sheet.py` (whole deck in one image), `render.ps1 -Slides` (re-render only changed slides) and `-Width` (default 1280 px), and a "Keeping token use down" section in `KIT.md`.
- `tools/render.py`: one render command for Windows (PowerPoint), Mac (PowerPoint via AppleScript, staged in its sandbox folder) and anywhere with LibreOffice; `--slides`, `--width`, `--sheet`.
- Style presets: Visual, Balanced, Lecture (plus Faithful to Chris), a shipped side-by-side `setup/presets/preview.png`, and `setup/style_check.py` for the one-time calibration render.
- `examples/meetings/` replaces `updates/` (now holds the proposal kickoff too).
- `tools/slide_copy.py`: copy real slides across decks and swap text (keeping run formatting) and pictures. Faithful to Chris now builds from his actual slides, with a pattern table pointing to each one.
- Preset (text density) and base (look) are separate choices. Every preset builds from the example slides; on a template base they're restyled to its theme (`slide_copy.restyle`, `theme_palette`, `fit_title`). Setup shows `setup/presets/presets.png` and `bases.png`. Settings key `template` is now `base`.
- Presets are now three text levels on one layout library: Minimal text, Balanced (Chris's style), Text-heavy. Layouts live in `setup/patterns.md` (user's own accepted decks first, then the author's examples); "Faithful to Chris" is Balanced on the `chris` look.
- Minimal text (presentation-first: dark slides, huge numbers, icon line) and Text-heavy (reading-first: table, numbered rows, sidebar callout, abstract) get their own layouts; Balanced is unchanged.
- `tools/doctor.py` (checks Python, packages, renderer, kit files, workspace) and `setup/setup_workspace.py` (writes the setup answers in one deterministic step; `--update` keeps the corrections list). Setup README rewritten as the step-by-step interview.
- README: install for Claude Code (`~/.claude/skills/deck-kit/`) and Codex (`~/.agents/skills/deck-kit/`), setup, use, updating.
- Setup: says up front that every answer can be changed later; opens preview images on screen; labels Balanced and the `chris` look as Chris You's own.
- Setup's look question is a default, not a lock (any deck can use another look on request; KIT.md says so); two institutional template options merged into one.
- One style file: style.md holds look, text density, a Writing section (Chris's rules by default, from `setup/writing-chris.md`) and corrections. Setup question 7: Chris's rules, describe your own, or an existing writing skill/file. `tools/writing.md` removed.
- Base `ask` (no default look: asked at the start of each deck); each style check renders into its own `archive/style-check/<preset>-<base>/` folder. Both found in the first live setup test.
- Looks replace the single base: setup asks which looks the user works in (multi-select: the `chris` look, an institutional template, own past decks); with several, the kit picks per deck from context and says which in the pitch. `--import` copies the user's past decks into `accepted/my-past-decks/` as a look and a first source of layouts. Replaces the short-lived `ask` option.
- Said plainly for users (README, setup intro, workspace README) and the agent (KIT.md): settings and presets are starting points; any request in the moment wins.
- Setup's wrap-up mentions models: runs on the chat's model; Opus recommended for layout-heavy decks.
- `tools/library.py`: one contact sheet and slide index per deck in `accepted/` (incremental). KIT.md now has the agent look at the user's own decks on every deck for layouts, visuals, images, backgrounds and ideas, not just topic matches (a real-setup test only read their titles).
- From the Sonnet test batch: `tools/layouts.py` (Minimal and Text-heavy layouts, no longer buried in setup); helpers default to the `chris` look with `use_look()` to switch; Lucide misses suggest close names; text matching ignores non-breaking spaces; tuple swaps warn on a run-count mismatch; `swap_picture` handles grouped/vector icons; `restyle` takes custom colors and a title font; `inventory --slide N`; Balanced says copy the layout, not the word count (~30-45 words).
- Reverted the Balanced word budget: Chris preferred the first real-setup deck at his examples' own density (about 65 words/slide) over the trimmed rerun.
- `keep_only` keeps slides in the order given; `duplicate_slide` reuses a slide on its own layout (for building on a user's own deck), both found building on Chris's dissertation deck.
- Simpler own decks: setup just copies decks to learn from into `accepted/my-examples/` (no indexing step or report); contact sheets build quietly at the first deck. Revising an old deck is an everyday "revise my <deck>" request, from anywhere.
- Past decks get their own top-level `past-decks/` folder (decks made before the kit, good or rough); `accepted/` is only decks finished with the kit. The library index moved to `<workspace>/.library/` and covers both.
- Dropped `icons/flat/` and `icons/health/`: reverse image search traced them to stock sites (Vecteezy, Flaticon) and a company logo, with product photos mixed in. The Kickoff (slides 5, 6, 9, 14) and Directors (slide 8) examples now use Lucide icons in their place. `swap_picture` now drops the replaced image from the file instead of leaving it packed inside.
- Added `examples/meetings/2026-10-12 CANOPY Working Session.pptx` (8 slides, speaker notes on 7), the newest proposal deck.
