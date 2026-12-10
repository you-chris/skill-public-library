# Style guide (preset: Balanced (Chris's style))

_Chris You's own density: a label and one short line per point, with an icon or picture on most slides. On the Chris look this is "faithful to Chris": copy his example slides closely (never his logos or names). He runs it on Claude Opus (recommended, not required)._

Read this before every build. Everything here is a default: apply it with judgment per deck, and say in the pitch when you're bending one and why.

## Look
- **Layouts:** from `setup/patterns.md` (the user's `my-examples/` and accepted decks first, then Chris's examples), copied with `tools/slide_copy.py`.
- **Colors, fonts, title slide and footer:** from the look picked for the deck (`looks` in `settings.json`).
- **Images:** real material first (screenshots, charts, photos). Generated images share one saved prompt. Screenshots get a thin gray border.
- **Icons on most slides:** one per card or step, one style per slide.
- **Patterns as they are:** Chris's example slides are this preset's density. Copy them closely, with their structure and roughly their amount of text, and swap the words. Don't trim them toward Minimal.
- **Show it.** For each slide, ask what makes the point easiest to take in at a glance, and use that. Often it's a picture of the idea: a process as steps, a path, a before and after, who does what, a mock of what someone sees, a structure or map. Sometimes it's a graph of the numbers, whatever kind fits. Sometimes plain text is clearest. When it's a toss-up, lean toward showing over telling. When a slide shows a process, make it read as a flow: the eye follows one thing as it moves through the steps (a report comes in, gets sorted, reaches a person), connected by arrows or a path, with each step showing what happens to it. Visual narrative over a row of separate boxes. Chris's best examples of showing are the Director Update, the Tenant Help Chat Update (slides 1, 4, 5, 6, 8, 9) and the Ship Run Pipeline figure (`setup/patterns.md`, "Draw it out").
- **Use-case slides** are drawn mock-ups (question bubble, answer panel, benefit band), not screenshots or text cards. Keep only use cases no other slide already shows.
- In architecture figures, keep the use cases prominent and the architecture to about a third of the slide, with visually distinct zones.

## Text
- **On the slide:** a bold label plus one short line per point, and a one-line takeaway band where it helps; the fuller explanation goes in the speaker notes.
- **Show, don't tell:** a screenshot, a mock-up or a small diagram beats a description.
- 12 pt minimum for anything meant to be read; small text is fine inside mock-ups of an app.
- Titles state the point, short and plain ("From prompts to context", not "Overview"). Offer two or three options per slide.
- Check every number against its source before building, and flag a conflict with the user's own edit instead of changing it silently.

## Things I've corrected before
<!-- Only for lessons that fit no section above. The kit updates this file on its own as it learns: a correction that sharpens a rule above rewrites that rule instead. Keep the whole file short. -->
