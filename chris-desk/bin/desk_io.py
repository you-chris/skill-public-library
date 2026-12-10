"""Where the finished pages live, and the two small data files every page loads.

    outputDir      the desk's own pages: YYYY-MM-DD.html, archive.js, days.js, img/ (default <dataDir>/pages)
    oldBriefDir    optional: pages from an earlier tool, left exactly as they are, plus its .news_state.json
"""
import json
import os
from pathlib import Path

from common import DATA, config_path

DESK_DIR = config_path("outputDir") or DATA / "pages"
BRIEF_DIR = config_path("oldBriefDir")
OLD_STATE = BRIEF_DIR / ".news_state.json" if BRIEF_DIR else None
ARCHIVE_JS = DESK_DIR / "archive.js"
DAYS_JS = DESK_DIR / "days.js"


def load_archive():
    """archive.js is `window.DESK_ARCHIVE=[...];` One entry per item ever shown: d, t, s, g, u, k."""
    if not ARCHIVE_JS.exists():
        return []
    txt = ARCHIVE_JS.read_text(encoding="utf-8")
    return json.loads(txt[txt.index("["): txt.rindex("]") + 1])


def save_archive(entries):
    entries = sorted(entries, key=lambda e: (e["d"], e["t"]), reverse=True)
    body = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    DESK_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_JS.write_text("window.DESK_ARCHIVE=" + body + ";\n", encoding="utf-8")


def seed_archive_from_old_state():
    """One-time: bring the items from the old brief's state file into archive.js."""
    state = json.loads(OLD_STATE.read_text(encoding="utf-8")).get("shown", {})
    entries = [{"d": v.get("shown_date", ""), "t": v.get("title", ""), "s": v.get("source", ""),
                "g": v.get("tags", []), "u": url, "k": "news"} for url, v in state.items()]
    save_archive(entries)
    return len(entries)


def scan_days():
    """date -> href from this folder's point of view. New pages win over old ones with the same date."""
    days = {}
    for f in (BRIEF_DIR.glob("????-??-??.html") if BRIEF_DIR else []):
        days[f.stem] = Path(os.path.relpath(f, DESK_DIR)).as_posix()
    for f in DESK_DIR.glob("????-??-??.html"):
        days[f.stem] = f.name
    return days


def save_days(days):
    DESK_DIR.mkdir(parents=True, exist_ok=True)
    DAYS_JS.write_text("window.DESK_DAYS=" + json.dumps(dict(sorted(days.items())), separators=(",", ":")) + ";\n", encoding="utf-8")


def seen_keys(exclude_date=None):
    """URLs and titles already shown on OTHER days, for de-duplication. A re-run of the same day never dedupes against itself."""
    from common import norm_title, norm_url
    arch = [e for e in load_archive() if e["d"] != exclude_date]
    return {norm_url(e["u"]) for e in arch if e.get("u")}, {norm_title(e["t"]) for e in arch}
