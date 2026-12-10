# ppt-partner

Rules for building PowerPoint decks and figures with this kit. Claude Code and Codex both read this file (through `SKILL.md`, `CLAUDE.md` or `AGENTS.md`). Everything here and in the user's `style.md` is a default, not a rule: judge each deck on its own terms, and when you bend a default, say so in the pitch in one line ("keeping the photo on the title slide as a mood-setter"). The user decides then, not after the build. Whatever the user asks for in the moment wins over settings, presets and this file; many users won't know the settings exist, so never tell them a request isn't allowed by their setup.

## Whose brand
The kit was built by Chris You, and its examples come from his decks at his own institution. **They are there only to show layouts, icons, designs and ways of drawing a point out.** The user's decks carry the user's own identity: their template, their name, their org if they have one (many users are individuals, for example someone applying for jobs, with no org at all). So:
- Never put the name, logo, footer, institution, project names or people from an example onto a user's slide. When you copy an example slide, swap every word and every picture that isn't a generic icon, and run `drop_footer(slide)`.
- Never assume an institution. If a slide needs one (a footer, a title-slide affiliation) and `settings.json` has none, leave it out or ask.
- Hidden slides, in examples or in the user's own decks, are never a reference: skip them when looking for layouts (the library index marks them HIDDEN).

## Two folders
**The kit** (this folder) is shared. Read from it; never write to it.
- `tools/`: `library.py` (indexes the user's own decks as contact sheets), `layouts.py` (the Minimal text and Text-heavy layouts), `slide_helpers.py` (box, text, icon, header, notes), `wireframe.py` (pitch sketches), `deck_guard.py` (protect edits, back up, lint, scrub hidden history), `render.py` (deck to PNGs on Windows, Mac or Linux), `contact_sheet.py` (all slides on one image), `slide_copy.py` (copy a real slide from any deck, then swap its words and pictures), `kit_paths.py` (finds the workspace and settings).
- `templates/`: empty by design. The user's own templates live in their workspace (`README.md` there).
- `examples/`: Chris You's finished decks, grouped as `talks/`, `meetings/` and `figures/`, some with short notes (`README.md` there). Layout reference only; logos removed.
- `icons/`: Lucide line icons (any concept, any color) plus a few hand-picked sets (`README.md` there).
- `setup/`: the first-run interview, style presets, and `workspace-starter/` (the empty workspace setup copies).
- `extras/animation/`: Morph and motion helpers. Only open it when the user asks for animation or motion.

**The workspace** belongs to the user. Setup creates it and records its path in `~/.ppt-partner.json`. Layout:
- `settings.json`: their setup answers. `style.md`: their whole style in one file: look, text density, writing rules and corrections. Read both before every build.
- `templates/`: their own templates (.potx/.pptx). Each one is a look in `settings.json`.
- `my-examples/`: their best slides or decks. Copy these layouts first, before Chris's examples.
- `working/<talk>/`: one folder per deck in progress, named `YYYY-MM-DD short-name` (the date of the talk). Holds `build.py`, the `.pptx`, `renders/` and that deck's assets.
- `accepted/<project>/`: decks finished with the kit, with their notes.
- `past-decks/`: other decks they made before the kit, good or rough; learn from them loosely and revise them on request.
- `archive/<talk>/`: backups and old versions.
- `images/`: approved images (and their footer image, if they set one), plus `image-prompt.md` if they generate images in one style.

## Starting
1. Read `~/.ppt-partner.json`. If it's missing, or the workspace it names doesn't exist, run setup first (`setup/README.md`). If something fails later (a missing package, no renderer), run `python <kit>/tools/doctor.py`.
2. Read the workspace's `settings.json` and `style.md`.
3. Check `working/`. One deck there: assume that's the one, and say so. Several: ask which. None: ask whether to start from a past deck (one of their own, anywhere on their computer, or a kit example), a template, or scratch. "Revise my <deck>" means that one. Copy the source into a new `working/<talk>/`; never edit the original.
4. If `my-examples/`, `accepted/` or `past-decks/` has any decks, quietly run `python <kit>/tools/library.py` (it only indexes new or changed decks, one contact sheet each), read `.library/INDEX.md` in the workspace, and look at the `sheet.png` of every deck that could help. Their own decks are the first place to look on every deck, whatever the topic: layouts, visual devices, images, figures, backgrounds, color, and ideas for how to show a point. Don't judge them by their titles alone. How closely to follow them is the user's call: anywhere from a loose source of ideas to the standard every deck matches ("make it like my job talk", "mostly my old style, a few new ideas"). Do what they say for that deck, and if it sounds like a standing preference, offer to note it in `style.md`. When revising an accepted deck, or making one for the same project, also read its notes (`- notes.md` beside it).

## Workflow
1. **Get the content.** Ask for an outline, notes or an old version. Don't invent facts, numbers or quotes. The style preset in `style.md` sets how much text goes on the slides; bend it for one deck when the context calls for it (a handout or a class deck people read on their own can carry more).
2. **Pitch the layout first.** For each slide, ask what makes the point easiest to take in at a glance, and use that. Often it's a picture of the idea: a process as steps, a path, a before and after, who does what, a mock of what someone sees, a structure or map. Sometimes it's a graph of the numbers, whatever kind fits. Sometimes plain text is clearest. When it's a toss-up, lean toward showing over telling. When a slide shows a process, make it read as a flow: the eye follows one thing as it moves through the steps (a report comes in, gets sorted, reaches a person), connected by arrows or a path, with each step showing what happens to it. Visual narrative over a row of separate boxes. Say in the pitch which form each slide takes (`setup/patterns.md`, "Draw it out", has examples). Then decide the title, a subtitle only if it adds something, and what goes where. How to show it follows `settings.json` `pitch`:
   - `text` (the default, cheapest): a short outline per slide in chat: the title, the subtitle, then one or two lines on what is drawn ("left to right: a stack of charts, the agent holding the trial rules, a ranked list with match bars, a coordinator calling patients"). Name the example slide you're drawing from. No image.
   - `wireframe`: only when the user asks for a wireframe (in that deck, or as their standing `pitch` setting). Write `working/<talk>/pitch.json` and run `python <kit>/tools/wireframe.py "<workspace>/working/<talk>/pitch.json"` (the format is in the script's header). Look at the PNG before sending it; a title that wraps onto the content shows up here first.
   Never make or offer a wireframe unless the user asks for one. For images, say where each one comes from and which you'd cut: real material first (screenshots, charts, figures, photos), generated images share one saved prompt, and decoration goes unless it's doing a job. Ask only questions whose answers change the slides. Build after the user agrees. If they say "just make it" or asked for samples, skip the pitch and build.
3. **Build with code.** Write `working/<talk>/build.py` (with your file-writing tool; long shell heredocs break on quotes) with `tools/slide_helpers.py` (its header shows the import). Pick the look (title slide, colors, fonts, footer) from `looks` in `settings.json`, unless the user asks for something else (another template, their own look, something new). Looks are: a path to one of their templates (open it with `slide_copy.open_deck`, then `layouts.deck_look`), `own` (the closest deck in `my-examples/` or `accepted/`), or `chris` (Chris You's navy-and-mint palette on a blank deck, with no logos; their `footer` image from `settings.json` if they set one). With one look, use it. With several, choose from what the deck is for, without asking: revising or continuing one of their decks means `own`; otherwise their first template, if any. Say which you picked in the pitch, in one line, so they can redirect. A different look on request is for that deck only and doesn't change `settings.json`. Match `style.md`. Build content slides from the pattern that fits each one's job (`setup/patterns.md`: the user's `my-examples/` and accepted decks first, then the kit examples): copy it with `slide_copy.py`, run `drop_footer(slide)` on anything copied from a kit example, then on a different look run `restyle(slide, theme_palette(prs))` so it takes the base's colors and fonts. When a slide is drawn, start from "Draw it out" in `setup/patterns.md` and use the drawing helpers in `slide_helpers.py` (`actor`, `arrow`, `num`, `window`, `placeholder_lines`, `meter`, `cols`, `rows`). Copied slides lose their hyperlinks automatically (`strip_links`). When an example, template or accepted deck has a shape the user likes (a card, a stat box, a logo), copy that shape rather than approximating it. When a slide should look like one in an example or past deck, copy that slide with `tools/slide_copy.py` and swap its words and icons, rather than redrawing a look-alike.
4. **Render and look.** Run `python <kit>/tools/deck_guard.py lint "<deck>"` for a quick list of suspects, then render with `python <kit>/tools/render.py "<deck>" --sheet` and look at every slide: first all of them at once in `renders/sheet.png`, then single PNGs wherever something looks off or needs a closer read. It uses PowerPoint on Windows or Mac, else LibreOffice; with LibreOffice, fonts can differ and Morph isn't shown, so don't chase font differences it shows. Lint only estimates; the renders are what count. Fix overflowing text, overlaps, uneven spacing, tiny fonts and anything that looks templated. Repeat until clean. Never hand over a deck you haven't looked at.
   **Alignment.** Lay out every slide from a grid: compute column x's and row y's once at the top of the slide's code (`cols()`, `rows()` in `slide_helpers.py`) and place every card, icon and arrow from them; never type a one-off coordinate for something that sits beside something else. Arrows start and end on box edges. A copied example slide keeps its own grid; don't nudge its shapes by eye. Lint lists sibling cards whose edges almost line up; fix each one.
5. **Put text where it belongs.** On the slide, as much as the preset allows; the rest goes in the speaker notes. Either way, show rather than tell: a screenshot, mock or example beats a bullet describing it.
6. **Hand over.** First run `python <kit>/tools/deck_guard.py scrub "<deck>" --title "<deck title>"`: a deck that started from another deck carries its edit history (with editors' email addresses), old title and thumbnail inside the file, and scrub strips them without touching the slides. Then give the path to the deck and a one-line summary per slide, and show a PNG or two if your app can display images. Mention anything you weren't sure about.

## Keeping token use down
Looking at images is the most expensive thing the kit does: one slide PNG costs about as much as a page of text, every time it's opened.
- **One sheet first.** Look at the whole deck through `contact_sheet.py`; open single slides only where something needs a closer look.
- **Re-render only what changed.** After a round that touched slides 3 and 5, run `render.py ... --slides 3,5` and look at just those (and the sheet if the change could affect neighbours).
- **Lint before rendering.** `deck_guard.py lint` catches overflow and tiny text without an image.
- **Patch, don't rebuild.** In later rounds, change only the slides in play rather than regenerating and re-checking the whole deck.
- **Don't browse to find things.** Pick examples from `examples/README.md`, find icons with `find_lucide("word")` (never list `icons/lucide/svg/`), and inspect a slide with `deck_guard.py inventory <deck> --slide N` instead of rendering it or listing a whole deck.
- **Read extras only when asked.** Animation and the full example notes stay closed unless the task needs them.
- **Pitch in text.** The pitch is words in chat, not an image, unless the user asks for a wireframe.

## What usually costs extra rounds
Learned across the kit's example decks. Apply these unless the user's `style.md` says otherwise.
- **Settle the one-line message before any slide.** Most extra rounds come from the framing, not the layout. Pitch two or three framings in a line each.
- **Show two or three layouts side by side** when the structure is open. A decision comes in one round.
- **Real use cases and real output beat principles.** A mock of what a tool actually produces works; bullets describing it don't.
- **Ground every box, number and label in a source** (their notes, the draft, the data). Never invent one, and flag a conflict with the user's edit instead of changing it.
- **People read arrows and bands literally.** Per-item arrows mean narrow access; a split band means different access. Connect boxes edge to edge.
- **Don't merge two dense figures onto one slide.** Slim one instead.
- **Fewer words wins.** Final hand edits almost always remove text.

## Writing
Slide text and speaker notes follow the Writing section of the user's `style.md`. If `settings.json` names a `writing_guide` (a writing or humanizer skill such as `stop-slop`, or a style-guide file), follow that first and use the Writing section for anything it doesn't cover. Offer two or three title options when a title matters.

## Revisions and edit safety
The user edits the .pptx by hand between rounds (adds screenshots, tweaks text). `build.py` regenerates the whole deck, so a blind rebuild erases those edits.
- Before every rebuild, run `deck_guard.py check "<deck>"`, then `deck_guard.py backup "<deck>"` (add `--user-edits` when `check` said EDITED). Backups go to `archive/<talk>/`; only the newest `keep_backups` plain backups are kept, and user-edit snapshots always stay.
- If `check` says EDITED, or finds no stamp, the user has probably changed the deck. Carry each listed change into `build.py`, and tell them what you carried over and anything you couldn't. `check` compares text and pictures, not positions: also build the old `build.py` to a scratch file and `diff` against their deck, since moved or resized shapes are edits too.
- `settings.json` `revisions` decides the file: `in-place` patches the same deck (after the backup above); `new-file` saves `deck v2.pptx` with its own `build_v2.py`. Never let one version's script save over another's.
- After a build you're handing over, run `deck_guard.py scrub "<deck>"` and then `deck_guard.py stamp "<deck>"` (in that order, so the stamp matches the file they get) so the next round can tell what they changed.
- Ask before writing into any shared or synced folder (OneDrive, SharePoint, Teams, a shared drive). Never delete or overwrite a file there without the user saying so for that file.

## Finishing
- Copy the final deck into `accepted/<project>/` with a dated, clean name, write its notes (below), and move the talk folder to `archive/`.
- Then clean up per `settings.json` `cleanup`: `ask` lists the drafts, renders and old versions you'd delete and what you'd keep, and waits; `auto` deletes renders, drafts and one-off scripts but keeps the final deck, `build.py`, the notes, source images and user-edit snapshots; `never` leaves everything.

## Deck notes
Every accepted deck gets a short note beside it, `<same name> - notes.md`, so anyone revising it later knows how it got there. Keep it under about 12 lines:
- **Brief**: audience, talk or lecture, length, the one-line message it ended on.
- **How we got here**: number of versions and the 2-5 turning points (what got pushed back on, what changed).
- **Final hand edits**: what the user changed themselves in the last version. These are the clearest signal of taste.
Lessons that would apply to other decks don't go in the note: they go into `style.md` (next section).

## Learning
The kit learns the user's taste on its own, as it goes, in `style.md`. Don't ask permission; tell them in one line what you changed ("Noted in your style: subtitles are a fact line, not a description").
- **When to write:** whenever the user corrects the look or wording, rejects a layout, edits a deck by hand (what `deck_guard.py check` finds is the clearest signal), or praises something specific. Also when a deck is accepted: what took extra rounds, and what landed first time.
- **Where:** the section it belongs to (Look, Text, Writing). A rule that sharpens or contradicts an existing line replaces that line; don't add a second one. Only things that fit nowhere go under "Things I've corrected before", one dated line each.
- **Keep it short.** `style.md` is read before every build, so rewrite and merge rather than append: aim for under about 60 lines. Drop a line the user has since overruled. It is a style guide, not a diary: no deck names or one-off facts unless they're the example that makes a rule clear.
- Settings in `settings.json` (look, pitch, revisions) change only when the user says so.
