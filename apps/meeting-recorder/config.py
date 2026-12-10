"""Settings for the recorder, read once at start-up.

`personal-config.json` (your own values; never shared) wins; otherwise `config.example.json`, whose
defaults need no vault and no Claude: record, transcribe, save the transcript next to the recording.
Every path may start with `~`. See SETUP.md for what each key does.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load() -> dict:
    for name in ("personal-config.json", "config.example.json"):
        path = HERE / name
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    sys.exit("No config found: copy config.example.json to personal-config.json (see SETUP.md).")


def _path(value: str) -> Path | None:
    return Path(value).expanduser() if value else None


CONFIG = _load()

USER_NAME = CONFIG.get("userName") or "the user"
# Notes made during the meeting are filed under this heading, and the companion's Q&A under COMPANION_HEADING.
NOTES_HEADING = f"{USER_NAME}'s notes" if CONFIG.get("userName") else "Notes"
COMPANION_HEADING = f"Companion: what {USER_NAME} asked Claude during the meeting"
NOTES_TAG = CONFIG.get("notesTag") or "user_notes"

# Optional notes folder (an Obsidian vault, say). Empty = no vault: the companion and the word list work without it.
VAULT_ROOT = _path(CONFIG.get("vaultRoot", ""))
# Where a finished transcript is copied (empty = nowhere; it stays in the recording folder).
RAW_TRANSCRIPTS_DIR = _path(CONFIG.get("rawTranscriptsDir", ""))
# Start a background `claude -p "/transcript-note <file>"` after each copy (needs Claude Code and that skill).
AUTO_NOTE = bool(CONFIG.get("autoNote", False)) and VAULT_ROOT is not None and RAW_TRANSCRIPTS_DIR is not None
AUTO_NOTE_EXTRA_DIRS = [d for d in (_path(x) for x in CONFIG.get("autoNoteExtraDirs", [])) if d]

# Companion: ask Claude about the meeting while it runs.
PROMPT_FILE = HERE / (CONFIG.get("companionPromptFile") or "companion-prompt.default.md")
JARGON_HINT = CONFIG.get("jargonHint", "")  # e.g. "(ProjectX, TeamY, ...)": names Whisper tends to mishear
CONTEXTS_FOLDER = CONFIG.get("contextsFolder", "")  # vault-relative folder of one note per project
PROJECT_ALIASES = CONFIG.get("projectAliases", {})  # {"<note name>": ["words in a meeting title", ...]}
PRELOAD_SECTIONS = tuple(CONFIG.get("preloadSections", ["What this is", "Current state", "Open / blocking"]))

# Word list for Whisper.
PEOPLE_FILE = (VAULT_ROOT / CONFIG["peopleFile"]) if VAULT_ROOT and CONFIG.get("peopleFile") else None
ROSTER_FILE = _path(CONFIG.get("rosterFile", ""))

# Words that count as someone saying the user's name (Whisper often misspells it).
_names = [n for n in CONFIG.get("mentionNames", []) if n]
MENTION_RE = re.compile(r"\b(" + "|".join(re.escape(n) for n in _names) + r")\b", re.IGNORECASE) if _names else re.compile(r"(?!x)x")


def companion_prompt() -> str:
    """The companion's system prompt: the chosen file, with the shipped default's placeholders filled in."""
    text = PROMPT_FILE.read_text(encoding="utf-8")
    vault_help = ""
    if VAULT_ROOT:
        vault_help = (
            "You can read the user's notes folder for context"
            + (f": {CONTEXTS_FOLDER}/<Project>.md has each project's state" if CONTEXTS_FOLDER else "")
            + ". Only read when the question needs it (suggested questions usually do); speed matters more "
            "than completeness. Never write or edit anything."
        )
    return (
        text.replace("{{NAME}}", USER_NAME)
        .replace("{{JARGON}}", f" ({JARGON_HINT.strip('() ')}, ...)" if JARGON_HINT else "")
        .replace("{{NOTES_TAG}}", NOTES_TAG)
        .replace("{{VAULT_HELP}}", vault_help)
    )
