"""
Meeting companion: ask Claude about the meeting you're in ("catch me up",
"what was the ask?") from the live transcript, optionally with your notes
folder (vaultRoot in the config) as context.

One headless `claude` session per meeting, kept open so follow-ups reuse
the cached context instead of reloading it each time. Each question
sends only the transcript lines added since the previous one. Runs on
your Claude Code login (the same CLI the auto-note uses), not an API key.

Leaves nothing behind on purpose: --no-session-persistence (no session
transcript on disk) and disableAllHooks (none of your Claude Code hooks
run). Tools are limited to Read/Grep/Glob.

Separate process from the recorder: if it dies, the recording is untouched.
"""

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import config
from notes import read_notes

VAULT_ROOT = config.VAULT_ROOT
MODELS = {"Sonnet": "sonnet", "Haiku": "haiku", "Opus": "opus"}
DEFAULT_MODEL = "Sonnet"

SYSTEM_PROMPT = config.companion_prompt()

PRESETS = {
    "Catch me up": "Catch me up on the meeting so far: what's being discussed, any decisions, "
                   "and any open asks.",
    "Since last check": "What's been said since my last question? Only the new part.",
    "What was the ask?": "Looking at the whole meeting so far, not just the newest lines: what was the "
                         "most recent request, question or action item aimed at me (or at the group, that "
                         "I should respond to)? Quote it with its timestamp.",
    "Suggest questions": "Suggest 3 good, short questions I could ask right now about the current topic. "
                         "Not ones already asked or answered in the meeting. Use what you know about the "
                         "project" + (" from the vault" if VAULT_ROOT else "") + ". One line each.",
    "Ideas I could add": "Give me 3 ideas I could contribute on the current topic that nobody in the meeting "
                         "has raised yet. Draw on the field, published work"
                         + (" and my projects in the vault" if VAULT_ROOT else "") + ". "
                         "One or two lines each, specific enough to say out loud.",
}


LOG_NAME = "companion.md"

CONTEXTS_DIR = (VAULT_ROOT / config.CONTEXTS_FOLDER) if VAULT_ROOT and config.CONTEXTS_FOLDER else None
# Meeting-name words that point at a project, beyond the project's own
# file name (which always matches). Lowercase. From the config.
PROJECT_ALIASES = config.PROJECT_ALIASES
# The short sections worth having up front (~1-2k tokens); the rest of the
# file (Confirmed, Floated: often 10k+ tokens) is read only when needed.
PRELOAD_SECTIONS = config.PRELOAD_SECTIONS


def guess_projects(meeting_name: str) -> list[Path]:
    """Contexts files the meeting name points at, at most two."""
    if CONTEXTS_DIR is None or not CONTEXTS_DIR.is_dir():
        return []
    name = meeting_name.lower()
    hits = []
    for path in sorted(CONTEXTS_DIR.glob("*.md")):
        words = [path.stem.lower()] + PROJECT_ALIASES.get(path.stem, [])
        if any(re.search(rf"\b{re.escape(w)}", name) for w in words):
            hits.append(path)
    return hits[:2]


def project_preload(meeting_name: str) -> str:
    """The key sections of the likely projects' Contexts files, so the first
    answer (and "Suggest questions") doesn't have to go looking."""
    out = []
    for path in guess_projects(meeting_name):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        keep, sections = False, []
        for line in text.splitlines():
            if line.startswith("## "):
                keep = line[3:].strip().startswith(PRELOAD_SECTIONS)
            if keep:
                sections.append(line)
        if sections:
            rel = path.relative_to(VAULT_ROOT).as_posix()
            out.append(f"Likely project from the meeting name: {path.stem}. Key sections of {rel} "
                       f"(Read the full file for Confirmed / Floated detail):\n" + "\n".join(sections))
    return "\n\n".join(out)


def companion_section(session_dir: Path) -> str:
    """The meeting's Q&A log as a raw section to append to transcript.md,
    or "" if the companion wasn't used. Read when the transcript is
    assembled, so questions asked while it was transcribing are in too."""
    log_path = session_dir / LOG_NAME
    if not log_path.exists():
        return ""
    log = log_path.read_text(encoding="utf-8").strip()
    if not log:
        return ""
    return (f"\n\n---\n\n## {config.COMPANION_HEADING}\n\n"
            f"_Raw log from the live meeting companion. {config.USER_NAME}'s questions show what they lost track of "
            "or cared about. Claude's answers were based on a soft-realtime transcript (~10s behind, "
            "no per-speaker split, names sometimes misheard), so the transcript above is the record "
            "where they disagree._\n\n" + log + "\n")


def clean(text: str) -> str:
    """Backstop for the plain-text rules the model sometimes ignores (no
    markdown bold, no em/en dashes). Run on a whole answer, never on stream
    chunks: a dash or "**" can be split across two chunks. The page does
    the same to its running copy (cleanAnswer in ui/index.html)."""
    text = text.replace("**", "")
    text = re.sub(r"\s*—\s*", ", ", text)
    return text.replace("–", "-")


def claude_path() -> str:
    return shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")


class Companion:
    """Owns one claude process for one meeting. Thread-safe enough for a Tk
    app: ask() is called from the UI thread, and everything coming back
    (text chunks, done, errors) goes into self.events for the UI to poll."""

    def __init__(self, model_label: str, meeting_name: str, live_path: Path):
        self.model_label = model_label
        self.meeting_name = meeting_name
        self.live_path = live_path
        self.events: queue.Queue = queue.Queue()  # ("text", str) | ("done", info) | ("error", str)
        self.proc: subprocess.Popen | None = None
        self.busy = False
        self.sent_lines = 0  # transcript lines already given to this session
        self._first = True
        self._sent_notes = ""  # the user's notes as last given to this session
        # Q&A log, appended to transcript.md after Stop (see companion_section()).
        self.log_path = live_path.parent / LOG_NAME
        self._pending: tuple[str, str] | None = None  # (time asked, what the user asked)
        self._answer_parts: list[str] = []

    def _start(self):
        # A fresh process knows nothing yet, so it gets the whole transcript.
        self._first, self.sent_lines, self._sent_notes = True, 0, ""
        settings = json.dumps({"disableAllHooks": True})
        cmd = [claude_path(), "-p", "--input-format", "stream-json", "--output-format", "stream-json",
               "--verbose", "--include-partial-messages",
               "--model", MODELS[self.model_label], "--effort", "medium",
               "--no-session-persistence", "--settings", settings,
               "--tools", "Read,Grep,Glob", "--append-system-prompt", SYSTEM_PROMPT]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen(cmd, cwd=str(VAULT_ROOT or self.log_path.parent), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                     bufsize=1, creationflags=flags)
        threading.Thread(target=self._read_loop, args=(self.proc,), daemon=True).start()

    def _read_loop(self, proc: subprocess.Popen):
        streamed = False  # got partial text this turn, so skip the full message repeat
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue  # stray non-JSON output (warnings)
            kind = event.get("type")
            if kind == "stream_event":
                delta = event.get("event", {}).get("delta", {})
                if delta.get("type") == "text_delta":
                    streamed = True
                    self._emit_text(delta.get("text", ""))
            elif kind == "assistant" and not streamed:
                for block in event.get("message", {}).get("content", []):
                    if block.get("type") == "text":
                        self._emit_text(block.get("text", ""))
            elif kind == "result":
                streamed = False
                if event.get("is_error"):
                    error = str(event.get("result") or event.get("subtype"))
                    self._log_answer(f"(error: {error})")
                    self.busy = False
                    self.events.put(("error", error))
                else:
                    self._log_answer(clean("".join(self._answer_parts)).strip())
                    self.busy = False
                    self.events.put(("done", {"seconds": event.get("duration_ms", 0) / 1000}))
        # stdout closed: the process exited.
        if self.busy:
            code = proc.wait()
            self._log_answer(f"(no answer: Claude stopped, exit {code})")
            self.busy = False
            self.events.put(("error", f"Claude stopped unexpectedly (exit {code}). If it says the login "
                                      "expired, run `claude` then /login in a terminal."))

    def _emit_text(self, text: str):
        self._answer_parts.append(text)
        self.events.put(("text", text))

    def _log_answer(self, answer: str):
        """Append one finished Q&A to companion.md. Never raises: losing a
        log entry mustn't break the answer on screen."""
        if self._pending is None:
            return
        asked_at, asked = self._pending
        self._pending, self._answer_parts = None, []
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"**[{asked_at}] {config.USER_NAME} asked:** {asked}\n\n"
                        f"**[{time.strftime('%H:%M:%S')}] Claude ({self.model_label}):**\n{answer}\n\n")
        except Exception as e:
            print(f"[companion] couldn't write {self.log_path}: {e}")

    def _new_transcript(self) -> str:
        if not self.live_path.exists():
            return ""
        lines = [l for l in self.live_path.read_text(encoding="utf-8").splitlines() if l.startswith("[")]
        new = lines[self.sent_lines:]
        self.sent_lines = len(lines)
        return "\n".join(new)

    def ask(self, question: str, label: str | None = None) -> bool:
        """Send a question. label is what goes in the log ("Catch me up"
        for a preset); defaults to the question itself. False if one is
        already being answered."""
        if self.busy:
            return False
        self._pending = (time.strftime("%H:%M:%S"), label or question)
        self._answer_parts = []
        try:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            # The transcript goes in tagged as background, apart from the
            # question, so the model reads one running transcript instead of
            # taking each new chunk as the topic (see SYSTEM_PROMPT).
            new = self._new_transcript()
            parts = []
            if self._first:
                preload = project_preload(self.meeting_name)
                if preload:
                    parts.append(f"<project_context>\n{preload}\n</project_context>")
                parts.append(f'<transcript meeting="{self.meeting_name}">\n{new or "(nothing yet)"}\n</transcript>')
            elif new:
                parts.append(f"<transcript_continues>\n{new}\n</transcript_continues>")
            notes = read_notes(self.live_path.parent)
            if notes and notes != self._sent_notes:
                parts.append(f"<{config.NOTES_TAG} latest_version=\"true\">\n{notes}\n</{config.NOTES_TAG}>")
                self._sent_notes = notes
            parts.append(f'<question asked_at="{time.strftime("%H:%M:%S")}">\n{question}\n</question>')
            message = {"type": "user", "message": {"role": "user", "content": "\n".join(parts)}}
            self.busy = True
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
            self._first = False
            return True
        except Exception as e:
            self._log_answer(f"(no answer: couldn't reach Claude: {e})")
            self.busy = False
            self.events.put(("error", f"Couldn't reach Claude: {e}"))
            return True

    def close(self):
        """End the session in the background (never blocks the UI)."""
        proc, self.proc = self.proc, None
        if proc is None:
            return

        def _end():
            try:
                proc.stdin.close()  # ends the session cleanly
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
        threading.Thread(target=_end, daemon=True).start()
