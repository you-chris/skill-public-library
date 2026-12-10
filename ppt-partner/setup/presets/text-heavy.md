# Style guide (preset: Text-heavy)

_Reading-first: slides structured like a report page, so they make sense with no one presenting. For teaching, handouts, and decks people read on their own._

Read this before every build. Everything here is a default: apply it with judgment per deck, and say in the pitch when you're bending one and why.

## Look
- **Its own layouts, not Balanced with words added:** a title and a gray subtitle that states the takeaway; content in a main column with a sidebar callout on the right (a tinted box with a small all-caps label); tables for anything with rows and columns; numbered rows with a bold name and full sentences, divided by thin rules; an "in this deck" box or a short abstract on the second slide when the deck is long. The cover stays the base's own title slide, as in Balanced. The pieces are in `tools/layouts.py` (`report_head`, `report_table`, `numbered_rows`, `sidebar`). Borrow structure from `setup/patterns.md` when it fits.
- **Colors, fonts, title slide and footer:** from the look picked for the deck (`looks` in `settings.json`).
- **Images:** real material first (screenshots, charts, photos). Generated images share one saved prompt. Screenshots get a thin gray border.
- **Few icons:** the words carry it; use a figure or chart when it holds content, and cite its source in small type.

## Text
- **On the slide:** full sentences are fine, up to about 6 points or 60 words per slide, each one complete thought. Bold the key term so it can be skimmed.
- Speaker notes hold what you'd say beyond the slide: examples, questions for the room, timing.
- 13 pt minimum for body text, 11 pt for sources and small labels; go bigger in a large room.
- Titles state the point, short and plain ("From prompts to context", not "Overview"). Offer two or three options per slide.
- Check every number against its source before building, and flag a conflict with the user's own edit instead of changing it silently.

## Things I've corrected before
<!-- Only for lessons that fit no section above. The kit updates this file on its own as it learns: a correction that sharpens a rule above rewrites that rule instead. Keep the whole file short. -->
