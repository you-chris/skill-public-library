"""
Your own meeting notes: one notepad where each line is stamped with
the time you started typing it, in the transcript's [HH:MM:SS] format.

Before a recording exists, the notepad saves to a draft (so notes written
ahead of a meeting survive closing the app); at Start the draft moves
into the session's notes.md. The companion reads notes.md with each
question, and after Stop it's appended to transcript.md (notes_section()),
so the auto note sees it.
"""

from pathlib import Path

import config

NOTES_NAME = "notes.md"
DRAFT_PATH = Path(__file__).parent / "notes_draft.md"


def load_draft() -> str:
    try:
        return DRAFT_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def save_draft(text: str):
    if text.strip():
        DRAFT_PATH.write_text(text, encoding="utf-8")
    else:
        DRAFT_PATH.unlink(missing_ok=True)


def write_notes(session_dir: Path, text: str):
    path = session_dir / NOTES_NAME
    if text.strip():
        path.write_text(text.strip() + "\n", encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def read_notes(session_dir: Path) -> str:
    try:
        return (session_dir / NOTES_NAME).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def notes_section(session_dir: Path) -> str:
    """The notes as a section to append to transcript.md, or "" if none."""
    notes = read_notes(session_dir)
    if not notes:
        return ""
    return (f"\n\n---\n\n## {config.NOTES_HEADING}\n\n"
            f"_Written by {config.USER_NAME}, so they're the most reliable record of what mattered. "
            "Each line's time is when he started writing it and matches the transcript's times; lines "
            "from before the recording started were written ahead of the meeting._\n\n" + notes + "\n")
