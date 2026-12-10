# Style guide (preset: Minimal text)

_Presentation-first: slides meant to be seen from the back of the room, not read. Numbers, icons and pictures carry each slide; the speaker and the notes carry the explanation._

Read this before every build. Everything here is a default: apply it with judgment per deck, and say in the pitch when you're bending one and why.

## Look
- **Its own layouts, not Balanced with words removed:** one idea per slide; full dark slides for titles and headline numbers; numbers at 80 pt and up with one word under them, separated by thin rules rather than boxed in cards; processes as big icon circles on a single line. The pieces are in `tools/layouts.py` (`dark_slide`, `big_title`, `stat_row`, `icon_line`). Borrow structure from `setup/patterns.md` when it helps, then strip the cards and chrome.
- **Colors, fonts, title slide and footer:** from the look picked for the deck (`looks` in `settings.json`).
- **Images:** real material first (screenshots, charts, photos). Generated images share one saved prompt. Screenshots get a thin gray border.
- **More imagery:** an icon or a full picture for every point.
- If a slide holds more than one idea, split it into two slides. Plenty of empty space.

## Text
- **On the slide:** the title and short labels only. No sentences; anything that needs one goes in the speaker notes.
- **Show, don't tell:** a screenshot, a drawn mock-up of the thing at work, or a small diagram instead of a description.
- 14 pt minimum for anything meant to be read.
- Titles state the point, short and plain ("From prompts to context", not "Overview"). Offer two or three options per slide.
- Check every number against its source before building, and flag a conflict with the user's own edit instead of changing it silently.

## Things I've corrected before
<!-- Only for lessons that fit no section above. The kit updates this file on its own as it learns: a correction that sharpens a rule above rewrites that rule instead. Keep the whole file short. -->
