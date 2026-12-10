# Animation (optional extra)

Only use this when the user asks for animation or motion. Static decks are the default.

- `playbook.md`: a short list of deck-wide motion themes, the one engine they all share, and the gotchas found so far. Propose at most one theme per deck, in the pitch, and plan it with the deck rather than adding it to a finished one.
- `motion.py`: helpers for that engine (`add_morph`, `named`, `split_pieces`, `spotlight`, `animate`, `add_fade` and more). Its header shows the import.

Limits:
- Morph and animations play in PowerPoint (Windows or Mac, Microsoft 365 or 2019+). LibreOffice and Google Slides don't play Morph, and a PNG render only shows each slide's end state, so check motion in PowerPoint itself.
- This part of the kit is less tested than the rest. Expect a round or two of tuning.
