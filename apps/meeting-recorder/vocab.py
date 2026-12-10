"""
Names and jargon for Whisper, gathered fresh on every run (from your people
list and roster, if the config names them) so the list keeps up with new
projects and people without hand edits.

Two things come out of here:
  - hotwords(meeting): one comma-separated string to pass as faster-whisper's
    `hotwords` (final pass) or `initial_prompt` (live pass). Most important
    first, since Whisper only reads the start of a long prompt: names in the
    meeting title, then your own terms (vocab.txt), then the people in your
    people file (config: peopleFile), then the roster (config: rosterFile). (Acronyms spelled out letter by letter,
    like IRB, come out fine without help; ones said as words go in vocab.txt.)
  - apply_fixes(text): find-and-replace for errors that keep coming back no
    matter the prompt (fixes.txt, "wrong => right", whole words, any case).

Every source is optional: a missing file just contributes nothing.
"""

import re
from pathlib import Path

import config

HERE = Path(__file__).parent
USER_MD = config.PEOPLE_FILE
SHIFT_ROSTER = config.ROSTER_FILE
# Your own word lists: personal-vocab.txt, personal-vocab_exclude.txt and personal-fixes.txt win over the
# shipped examples (vocab.example.txt, ...), so your lists stay out of anything you share.
EXTRA_FILE = HERE / ("personal-vocab.txt" if (HERE / "personal-vocab.txt").exists() else "vocab.example.txt")
EXCLUDE_FILE = HERE / ("personal-vocab_exclude.txt" if (HERE / "personal-vocab_exclude.txt").exists() else "vocab_exclude.example.txt")
FIXES_FILE = HERE / ("personal-fixes.txt" if (HERE / "personal-fixes.txt").exists() else "fixes.example.txt")

# Whisper's prompt window is small and a long one can make it ramble, so
# stop adding terms past this many characters (~120 tokens).
MAX_CHARS = 450

TITLE_STOPWORDS = {
    "meeting", "with", "and", "the", "for", "on", "of", "sync", "call", "chat",
    "team", "internal", "full", "post", "pre", "catch", "up", "review", "test",
}


def _read(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _title_names(meeting: str) -> list[str]:
    """Capitalized words from a session name like
    '2026-10-06_Meeting with Sam and Alex_09-01-02'."""
    words = re.findall(r"[A-Za-z][A-Za-z'\-]+", meeting or "")
    return [w for w in words if w[0].isupper() and w.lower() not in TITLE_STOPWORDS]


def _extra_terms() -> list[str]:
    lines = (line.split("#", 1)[0].strip() for line in _read(EXTRA_FILE).splitlines())
    return [line for line in lines if line]


def _excluded_terms() -> list[str]:
    """Names to keep out of the hotwords even when the vault lists them
    (vocab_exclude.txt): ones Whisper keeps swapping in for someone else."""
    lines = (line.split("#", 1)[0].strip() for line in _read(EXCLUDE_FILE).splitlines())
    return [line for line in lines if line]


def _user_people() -> list[str]:
    """Bold names under the people file's '## People' heading."""
    text = _read(USER_MD)
    m = re.search(r"^## People\n(.*?)(?=^## )", text, re.S | re.M)
    if not m:
        return []
    return [re.sub(r"[()]", "", n).strip() for n in re.findall(r"\*\*([^*]+)\*\*", m.group(1))]


def _roster_names() -> list[str]:
    """First column of every table row in the roster file."""
    names = []
    for line in _read(SHIFT_ROSTER).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells and cells[0] and cells[0] != "Name" and not set(cells[0]) <= set("-: "):
            names.append(cells[0])
    return names


def hotwords(meeting: str = "") -> str:
    groups = [_title_names(meeting), _extra_terms(), _user_people(), _roster_names()]
    excluded = {t.lower() for t in _excluded_terms()}
    terms, seen, length = [], set(), 0
    for group in groups:
        for term in group:
            key = term.lower()
            if key in seen or key in excluded:
                continue
            if length + len(term) + 2 > MAX_CHARS:
                return ", ".join(terms)
            seen.add(key)
            terms.append(term)
            length += len(term) + 2
    return ", ".join(terms)


def _load_fixes() -> list[tuple[re.Pattern, str]]:
    fixes = []
    for line in _read(FIXES_FILE).splitlines():
        line = line.split("#", 1)[0].strip()
        if "=>" not in line:
            continue
        wrong, right = (part.strip() for part in line.split("=>", 1))
        if wrong and right:
            fixes.append((re.compile(rf"(?<![\w-]){re.escape(wrong)}(?![\w-])", re.I), right))
    return fixes


_FIXES = None


def apply_fixes(text: str) -> str:
    global _FIXES
    if _FIXES is None:
        _FIXES = _load_fixes()
    for pattern, right in _FIXES:
        text = pattern.sub(right, text)
    return text


if __name__ == "__main__":
    import sys
    print(hotwords(sys.argv[1] if len(sys.argv) > 1 else ""))
