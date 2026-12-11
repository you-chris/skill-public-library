"""
Meeting Recorder: Start / Pause / Stop a recording, with an optional live
transcript and meeting companion while it runs. Stop transcribes and shows
the result.

One pywebview window (ui/index.html, rendered by Edge WebView2, so it's a
standalone app window, not a browser tab) over the same recording code as
before. The page polls Controller.poll() a few times a second for levels,
new live-transcript lines and companion answers; everything else is a
direct call from a button.

The old Tk window is still in app_tk.py.
"""

import ctypes
import gc
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import webview

from companion import Companion, DEFAULT_MODEL, MODELS, PRESETS, companion_section
from notes import load_draft, notes_section, save_draft, write_notes
from recorder_core import DualRecorder, LevelMonitor, list_available_devices, resolve_preview_devices
import config
from transcribe import build_transcript, copy_to_vault, is_test_meeting
from transcribe_upload import transcribe_upload, new_upload_output_path
from gpu_support import FINAL_MODEL, load_whisper_model

HERE = Path(__file__).parent
TITLE = "Meeting Recorder"
AUDIO_FILE_TYPES = ("Audio files (*.wav;*.mp3;*.m4a;*.mp4;*.aac;*.flac;*.ogg;*.wma)", "All files (*.*)")

LINE_RE = re.compile(r"^\[(\d\d:\d\d:\d\d)\] \*\*(.+?):\*\* (.*)$")
# Words that count as someone saying your name (config: mentionNames; Whisper often misspells it).
MENTION_RE = config.MENTION_RE


class LiveFollower:
    """Reads live.md as live_transcribe.py appends to it, one complete line
    at a time, as dicts for the page."""

    def __init__(self, path: Path):
        self.path = path
        self.pos = 0
        self.partial = b""

    def read_new(self) -> list[dict]:
        if not self.path.exists():
            return []
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = f.read()
        if not data:
            return []
        self.pos += len(data)
        complete, _, self.partial = (self.partial + data).rpartition(b"\n")
        out = []
        for line in complete.decode("utf-8", errors="replace").splitlines():
            m = LINE_RE.match(line)
            if m:
                t, who, text = m.groups()
                out.append({"t": t, "who": who, "text": text,
                            "mention": who != "You" and MENTION_RE.search(text) is not None})
            elif line.startswith("_") and "back on" in line:
                out.append({"note": line.strip("_ ")})
        return out


def flash_taskbar():
    """Blink the window's taskbar button until it's focused, if it isn't
    already in front. Windows only; silently does nothing elsewhere."""
    if os.name != "nt":
        return
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, TITLE)
    if not hwnd or user32.GetForegroundWindow() == hwnd:
        return

    class FLASHWINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                    ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]

    FLASHW_ALL, FLASHW_TIMERNOFG = 0x3, 0xC
    info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, FLASHW_ALL | FLASHW_TIMERNOFG, 0, 0)
    user32.FlashWindowEx(ctypes.byref(info))


def set_clipboard(text: str):
    """Put Unicode text on the Windows clipboard (CRLF line endings, so it
    pastes cleanly into Word, Teams and Notepad)."""
    CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x2
    kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p

    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    for _ in range(20):  # another app can hold the clipboard for a moment
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("the clipboard is busy; try again")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            raise ctypes.WinError()
    finally:
        user32.CloseClipboard()


class Controller:
    """Everything the page can call. Public methods are the page's API;
    state lives in underscore attributes so pywebview doesn't try to expose
    it to JavaScript."""

    def __init__(self):
        self._window = None
        self._recorder: DualRecorder | None = None
        self._preview: tuple[LevelMonitor, LevelMonitor] | None = None
        self._whisper_model = None  # lazy-loaded on first stop
        self._state = "idle"  # idle | recording | paused | transcribing
        self._rec_started = 0.0
        self._paused_total = 0.0
        self._paused_at = None
        self._session_dir: Path | None = None
        self._meeting_name = "meeting"
        self._in_person = False
        self._follower: LiveFollower | None = None
        self._reset_view = False
        self._live_on = False
        self._live_proc: subprocess.Popen | None = None
        self._live_stop_requested = False
        self._live_status = ""
        self._companion: Companion | None = None
        self._result = None  # finished transcription, handed to the page once
        # True from Start until the transcript is assembled: notes save to
        # the session's notes.md. Otherwise they're pre-notes for the next
        # meeting and save to the draft.
        self._notes_open = False
        self._lock = threading.Lock()

    # --- setup ---

    def init(self):
        mics, loopbacks = [{"index": None, "name": "Auto-detect"}], [{"index": None, "name": "Auto-detect"}]
        try:
            m, l = list_available_devices()
            mics += [{"index": d["index"], "name": d["name"]} for d in m]
            loopbacks += [{"index": d["index"], "name": d["name"]} for d in l]
        except Exception as e:
            # Non-fatal: auto-detect alone still works, just without a picker.
            print(f"[app] could not list audio devices, using auto-detect only: {e}")
        return {"mics": mics, "loopbacks": loopbacks, "models": list(MODELS), "default_model": DEFAULT_MODEL,
                "presets": list(PRESETS), "draft": load_draft()}

    def is_test(self, name: str):
        return is_test_meeting(name or "")

    def preview(self, on: bool, mic_index=None, sys_index=None):
        self._stop_preview()
        if not on:
            return {"ok": True}
        try:
            mic_device, sys_device = resolve_preview_devices(mic_index, sys_index)
            monitors = (LevelMonitor(mic_device), LevelMonitor(sys_device))
            for mon in monitors:
                mon.start()
            self._preview = monitors
            return {"ok": True}
        except Exception as e:
            return {"error": str(e)}

    def _stop_preview(self):
        if self._preview is not None:
            for mon in self._preview:
                mon.stop()
            self._preview = None

    def set_on_top(self, on: bool):
        if self._window is not None:
            self._window.on_top = bool(on)

    def save_notes(self, text: str):
        try:
            if self._notes_open and self._session_dir is not None:
                write_notes(self._session_dir, text or "")
            else:
                save_draft(text or "")
            return {"ok": True}
        except Exception as e:
            return {"error": f"Couldn't save notes: {e}"}

    def copy_text(self, text: str):
        try:
            set_clipboard(text)
            return {"ok": True}
        except Exception as e:
            return {"error": f"Couldn't copy: {e}"}

    def open_path(self, path: str):
        try:
            os.startfile(path)
        except Exception as e:
            return {"error": str(e)}

    # --- recording ---

    def start(self, opts: dict):
        if self._state != "idle":
            return {"error": "Already recording."}
        self._stop_preview()
        slug = (opts.get("name") or "").strip() or "meeting"
        try:
            recorder = DualRecorder(slug)
            recorder.start(mic_device_index=opts.get("mic"), sys_device_index=opts.get("sys"))
        except Exception as e:
            return {"error": f"Couldn't start recording: {e}"}
        self._recorder = recorder
        self._state = "recording"
        self._rec_started, self._paused_total, self._paused_at = time.time(), 0.0, None
        self._session_dir = recorder.session_dir
        self._meeting_name = slug
        self._in_person = bool(opts.get("in_person"))
        self._follower = LiveFollower(self._session_dir / "live.md")
        # Notes written ahead of time move from the draft into this meeting.
        try:
            write_notes(self._session_dir, opts.get("notes") or "")
            save_draft("")
        except Exception as e:
            print(f"[app] couldn't move pre-notes into the session: {e}")
        self._notes_open = True
        self._reset_view = True
        self._close_companion()
        self._live_proc = None
        if opts.get("live"):
            self.set_live(True)
        else:
            self._live_on = False
            self._live_status = "Live transcript is off. Turn it on any time; it catches up on what you missed."
        return {"ok": True, "mic": recorder.mic_device_name, "sys": recorder.sys_device_name}

    def pause_resume(self):
        if self._recorder is None:
            return {"state": self._state}
        if self._recorder.is_paused():
            self._recorder.resume()
            self._paused_total += time.time() - (self._paused_at or time.time())
            self._paused_at = None
            self._state = "recording"
        else:
            self._recorder.pause()
            self._paused_at = time.time()
            self._state = "paused"
        return {"state": self._state}

    def stop(self, opts: dict):
        """Stop and transcribe in the background. Meeting type and the vault
        option are read now, not at Start, so a wrong pick can be fixed
        mid-meeting."""
        if self._recorder is None:
            return {"error": "Not recording."}
        mic_path, sys_path = self._recorder.stop()
        self._recorder = None
        self._stop_live()
        self._live_status = "Transcribing. This can take a minute; you can still ask about the meeting."
        self._state = "transcribing"
        in_person, to_vault = bool(opts.get("in_person")), bool(opts.get("to_vault"))
        threading.Thread(target=self._transcribe, args=(mic_path, sys_path, in_person, to_vault),
                         daemon=True).start()
        return {"ok": True}

    def _transcribe(self, mic_path: Path, sys_path: Path, in_person: bool, to_vault: bool):
        try:
            if self._whisper_model is None:
                self._whisper_model = load_whisper_model(FINAL_MODEL)
            markdown, diarize_error, had_token = build_transcript(
                self._whisper_model, mic_path, sys_path, in_person=in_person)
            self._notes_open = False  # later typing is pre-notes for the next meeting
            markdown += notes_section(mic_path.parent) + companion_section(mic_path.parent)
            out_path = mic_path.parent / "transcript.md"
            out_path.write_text(markdown, encoding="utf-8")
            vault_dest = copy_to_vault(out_path) if to_vault else None
            self._result = {
                "kind": "recording",
                "transcript": str(out_path),
                "vault": str(vault_dest) if vault_dest else None,
                "test": is_test_meeting(mic_path.parent.name),
                "to_vault": to_vault,
                "speakers": self._speaker_note(diarize_error, had_token),
                "device": str(self._whisper_model.model.device),
            }
            try:
                os.startfile(out_path)
            except Exception:
                pass
        except Exception as e:
            self._result = {"error": f"Transcription failed: {e}"}
        self._release_model()
        self._live_status = ""
        self._state = "idle"

    def _release_model(self):
        """Give the post-meeting model's GPU memory back (about 4 GB for large-v3) instead of holding it until the app closes."""
        self._whisper_model = None
        gc.collect()

    def upload(self, to_vault: bool):
        if self._state != "idle" or self._window is None:
            return {"error": "Finish the current recording first."}
        picked = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=AUDIO_FILE_TYPES)
        if not picked:
            return {"ok": False}
        audio_path = Path(picked[0])
        self._state = "transcribing"
        self._live_status = f"Transcribing {audio_path.name}. This can take a while."
        threading.Thread(target=self._transcribe_upload, args=(audio_path, bool(to_vault)), daemon=True).start()
        return {"ok": True, "name": audio_path.name}

    def _transcribe_upload(self, audio_path: Path, to_vault: bool):
        try:
            out_path = new_upload_output_path(audio_path.stem)
            out_path, vault_dest, diarize_error, had_token = transcribe_upload(
                audio_path, out_path, whisper_model=self._whisper_model, to_vault=to_vault)
            self._result = {"kind": "upload", "transcript": str(out_path), "vault": str(vault_dest) if vault_dest else None,
                            "test": is_test_meeting(out_path.parent.name), "to_vault": to_vault,
                            "speakers": self._speaker_note(diarize_error, had_token), "device": None}
            try:
                os.startfile(out_path)
            except Exception:
                pass
        except Exception as e:
            self._result = {"error": f"Transcription failed: {e}"}
        self._release_model()
        self._live_status = ""
        self._state = "idle"

    @staticmethod
    def _speaker_note(diarize_error, had_token):
        if diarize_error:
            return f"Speakers weren't split: {diarize_error}"
        if not had_token:
            return "Speakers weren't split: no Hugging Face token (env var or hf_token.txt)."
        return None

    # --- live transcript ---

    def set_live(self, on: bool):
        """Works any time. Outside a recording it only sets whether the next
        Start turns the live transcript on."""
        self._live_on = bool(on)
        if self._recorder is None:
            return {"ok": True}
        if on:
            self._start_live()
        else:
            self._stop_live()
            self._live_status = "Live transcript is off. Turn it back on to fill the gap."
        return {"ok": True}

    def _start_live(self):
        """Launch live_transcribe.py as a separate, lower-priority process.
        Anything going wrong here is reported, never raised: the recording
        is already running and must keep running."""
        with self._lock:
            if self._recorder is None or not self._live_on:
                return  # stopped or turned off while waiting below
            if self._live_proc is not None and self._live_proc.poll() is None:
                # A previous run is still writing its last lines; two at once
                # would both write live.md. Wait for it.
                self._live_status = "Waiting for the previous live run to finish..."
                threading.Timer(1.0, self._start_live).start()
                return
            session_dir = self._session_dir
            try:
                (session_dir / "live.stop").unlink(missing_ok=True)
                python = Path(sys.executable)
                if python.name.lower() == "pythonw.exe":  # launched from the .bat
                    python = python.with_name("python.exe")
                log = open(session_dir / "live.log", "a", encoding="utf-8")
                flags = 0
                if os.name == "nt":
                    flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
                cmd = [str(python), "-u", str(HERE / "live_transcribe.py"), str(session_dir),
                       "--parent-pid", str(os.getpid())]
                if self._in_person:
                    cmd.append("--in-person")
                proc = subprocess.Popen(cmd, cwd=str(HERE), stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=subprocess.STDOUT, creationflags=flags)
                self._live_proc, self._live_stop_requested = proc, False
                self._live_status = "Live transcript is on. First lines in about 15 seconds."
                threading.Thread(target=self._watch_live, args=(proc,), daemon=True).start()
            except Exception as e:
                self._live_proc, self._live_on = None, False
                self._live_status = f"Live transcript couldn't start ({e}). The recording is fine."

    def _watch_live(self, proc: subprocess.Popen):
        """Notice if the live process dies on its own mid-recording, so the
        toggle doesn't claim it's still on."""
        proc.wait()
        if proc is self._live_proc and not self._live_stop_requested and self._recorder is not None:
            self._live_on = False
            self._live_status = ("Live transcript stopped unexpectedly (see live.log). "
                                 "The recording is fine; turn it on to retry.")

    def _stop_live(self):
        """Tell the live process to finish its last window and exit. Doesn't
        wait for it; keeps the handle so a quick re-toggle waits its turn."""
        self._live_stop_requested = True
        if self._session_dir is not None:
            try:
                (self._session_dir / "live.stop").touch()
            except Exception:
                pass

    # --- companion ---

    def ask(self, label: str, question: str, model: str):
        if self._session_dir is None:
            return {"error": "Start a recording first."}
        live_path = self._session_dir / "live.md"
        if not live_path.exists():
            return {"error": "No live transcript yet. Turn on Live transcript; it catches up on "
                             "everything said so far in a few seconds."}
        if self._companion is not None and self._companion.busy:
            return {"error": "Still answering the last question."}
        if self._companion is None or self._companion.model_label != model:
            self._close_companion()
            self._companion = Companion(model if model in MODELS else DEFAULT_MODEL, self._meeting_name, live_path)
        prompt = PRESETS.get(label, question)
        self._companion.ask(prompt, label=label if label in PRESETS else None)
        return {"ok": True, "model": self._companion.model_label}

    def _close_companion(self):
        if self._companion is not None:
            self._companion.close()
            self._companion = None

    # --- the page's heartbeat ---

    def poll(self):
        out = {"state": self._state, "live_on": self._live_on, "live_status": self._live_status}
        if self._recorder is not None:
            out["levels"] = list(self._recorder.get_levels())
            paused_now = time.time() - self._paused_at if self._paused_at else 0.0
            out["elapsed"] = int(time.time() - self._rec_started - self._paused_total - paused_now)
        elif self._preview is not None:
            out["levels"] = [self._preview[0].level, self._preview[1].level]
        else:
            out["levels"] = [0, 0]
        if self._reset_view:
            out["reset"], self._reset_view = True, False
            out["meeting"] = self._meeting_name
        lines = []
        if self._follower is not None:
            try:
                lines = self._follower.read_new()
            except Exception as e:
                print(f"[app] reading live.md: {e}")
        out["lines"] = lines
        if any(l.get("mention") for l in lines):
            flash_taskbar()
        events = []
        if self._companion is not None:
            q = self._companion.events
            while not q.empty():
                events.append(q.get_nowait())
            out["companion_busy"] = self._companion.busy
        out["answers"] = events
        if self._result is not None:
            out["result"], self._result = self._result, None
        return out

    def _on_closing(self, *args):
        self._stop_preview()
        if self._recorder is not None:
            self._recorder.stop()  # keeps the audio; transcribe it later with transcribe.py
        self._stop_live()
        self._close_companion()


def main():
    controller = Controller()
    try:  # fit the screen (logical pixels), leaving room for the taskbar
        height = min(880, webview.screens[0].height - 90)
    except Exception:
        height = 720
    window = webview.create_window(TITLE, str(HERE / "ui" / "index.html"), js_api=controller,
                                   width=560, height=height, min_size=(440, 560), background_color="#EDF0EC")
    controller._window = window
    window.events.closing += controller._on_closing
    webview.start()


if __name__ == "__main__":
    main()
