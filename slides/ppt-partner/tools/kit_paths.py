"""Where the kit and the user's workspace live, and the user's settings.

The kit (this repo) is shared and read-only. Each person's decks, style and settings
live in their own workspace, which setup creates and records in ~/.ppt-partner.json:

    {"kit": "/path/to/ppt-partner", "workspace": "/path/to/My Decks"}

PPT_PARTNER_WORKSPACE overrides the workspace and PPT_PARTNER_POINTER the pointer file (for testing; the old
DECK_KIT_* names still work).

Workspace layout:
    settings.json   answers from setup (see setup/README.md)
    style.md        the user's look, text rules and corrections
    working/<talk>/ decks in progress
    accepted/<project>/ decks finished with the kit, with their notes
    past-decks/     decks the user made before the kit (learned from, revised on request)
    archive/<talk>/ backups and old versions
    images/         the user's approved images
    .cache/icons/   rendered icon PNGs (safe to delete)
"""
import json
import os
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
POINTER = Path(os.environ.get("PPT_PARTNER_POINTER") or os.environ.get("DECK_KIT_POINTER")
               or Path.home() / ".ppt-partner.json")  # override for testing
LEGACY_POINTER = Path.home() / ".deck-kit.json"  # the kit was called deck-kit before 0.3.0
if not POINTER.exists() and LEGACY_POINTER.exists() and not (os.environ.get("PPT_PARTNER_POINTER")
                                                         or os.environ.get("DECK_KIT_POINTER")):
    try:  # one-time move of an old install's pointer, so build scripts that read ~/.ppt-partner.json work
        POINTER.write_text(LEGACY_POINTER.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError:
        POINTER = LEGACY_POINTER

DEFAULTS = {
    "revisions": "in-place",   # "in-place" (back up, then edit the same file) or "new-file" (deck v2.pptx ...)
    "keep_backups": 3,         # timestamped backups kept per talk; 0 keeps all
    "cleanup": "ask",          # when a deck is accepted: "ask", "auto" (renders and drafts) or "never"
    "preset": "balanced",      # "minimal-text", "balanced" (Chris's style) or "text-heavy"; style.md starts from it
    "looks": ["chris"],        # looks the user works in: "chris" (Chris You's palette, no logos), "own" (their decks in
                               # my-examples/, past-decks/ and accepted/), or a template path in templates/; with several, the kit picks per deck
    "footer": None,            # optional image (their name, logo or org) drawn on the Chris look; never a kit logo
    "pitch": "text",           # "text" (a short outline per slide, cheap) or "wireframe" (a gray-box PNG of every slide)
    "writing_guide": None,     # a writing skill or file to follow first; else style.md's Writing section
    "min_pt": 12,              # smallest readable font size lint accepts
}


def workspace():
    """The user's workspace folder, or None before setup has run."""
    env = os.environ.get("PPT_PARTNER_WORKSPACE") or os.environ.get("DECK_KIT_WORKSPACE")
    if env:
        return Path(env).expanduser()
    if POINTER.exists():
        ws = json.loads(POINTER.read_text(encoding="utf-8")).get("workspace")
        if ws:
            return Path(ws).expanduser()
    return None


def settings():
    """DEFAULTS overlaid with the workspace's settings.json."""
    s = dict(DEFAULTS)
    ws = workspace()
    if ws and (ws / "settings.json").exists():
        s.update(json.loads((ws / "settings.json").read_text(encoding="utf-8")))
    return s


def cache_dir():
    """Folder for rendered icon PNGs: the workspace's .cache/icons, else a temp folder."""
    ws = workspace()
    d = ws / ".cache" / "icons" if ws else Path(tempfile.gettempdir()) / "ppt-partner-icons"
    d.mkdir(parents=True, exist_ok=True)
    return d
