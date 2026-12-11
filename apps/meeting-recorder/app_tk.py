"""
Simple GUI: Start / Pause / Resume / Stop a meeting recording.
Stop automatically runs transcription and shows you the result.
"""

import gc
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from companion import Companion, DEFAULT_MODEL, MODELS, PRESETS, companion_section
from recorder_core import DualRecorder, LevelMonitor, list_available_devices, resolve_preview_devices
from transcribe import build_transcript, copy_to_vault
from transcribe_upload import transcribe_upload, new_upload_output_path
from gpu_support import FINAL_MODEL, load_whisper_model
from faster_whisper import WhisperModel

AUDIO_FILETYPES = [
    ("Audio files", "*.wav *.mp3 *.m4a *.mp4 *.aac *.flac *.ogg *.wma"),
    ("All files", "*.*"),
]


class LiveViewer:
    """Always-on-top window that follows live.md as live_transcribe.py
    appends to it. Closing it only hides it; the transcript keeps going."""

    LINE_RE = re.compile(r"^\[(\d\d:\d\d:\d\d)\] \*\*(.+?):\*\* (.*)$")

    def __init__(self, root: tk.Tk, status_var: tk.StringVar):
        self.win = tk.Toplevel(root)
        self.win.title("Live Transcript")
        self.win.geometry("560x680")
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.win.withdraw)

        top = ttk.Frame(self.win)
        top.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(top, textvariable=status_var, foreground="#666").pack(side="left")
        self.on_top_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Keep on top", variable=self.on_top_var,
                        command=lambda: self.win.attributes("-topmost", self.on_top_var.get())).pack(side="right")

        panes = ttk.PanedWindow(self.win, orient="vertical")
        panes.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        body = ttk.Frame(panes)
        self.text = tk.Text(body, wrap="word", state="disabled", font=("Segoe UI", 10),
                            padx=6, pady=4, borderwidth=1, relief="solid", height=12)
        scroll = ttk.Scrollbar(body, command=self.text.yview)
        self.text.config(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_config("time", foreground="#999")
        self.text.tag_config("you", foreground="#1a5fb4", font=("Segoe UI", 10, "bold"))
        self.text.tag_config("them", foreground="#333", font=("Segoe UI", 10, "bold"))
        self.text.tag_config("note", foreground="#999", font=("Segoe UI", 9, "italic"))
        panes.add(body, weight=3)

        panes.add(self._build_companion(panes), weight=2)

        self.path: Path | None = None
        self.meeting_name = "meeting"
        self.pos = 0
        self.partial = b""
        self.companion: Companion | None = None
        self._poll()
        self._poll_answers()

    def _build_companion(self, parent) -> ttk.Frame:
        frame = ttk.Frame(parent)

        presets = ttk.Frame(frame)
        presets.pack(fill="x", pady=(6, 4))
        self.ask_buttons = []
        for i, label in enumerate(PRESETS):
            b = ttk.Button(presets, text=label, command=lambda l=label: self.ask(l, PRESETS[l]))
            b.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 4, 0))
            presets.columnconfigure(i, weight=1)
            self.ask_buttons.append(b)

        ask_row = ttk.Frame(frame)
        ask_row.pack(fill="x", pady=(0, 4))
        self.question_var = tk.StringVar()
        entry = ttk.Entry(ask_row, textvariable=self.question_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self._ask_typed())
        b = ttk.Button(ask_row, text="Ask", command=self._ask_typed, width=6)
        b.pack(side="left", padx=(4, 0))
        self.ask_buttons.append(b)
        self.model_var = tk.StringVar(value=DEFAULT_MODEL)
        self.model_combo = ttk.Combobox(ask_row, textvariable=self.model_var, values=list(MODELS),
                                        state="readonly", width=7)
        self.model_combo.pack(side="left", padx=(4, 0))
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_changed)

        answers = ttk.Frame(frame)
        answers.pack(fill="both", expand=True)
        self.answer = tk.Text(answers, wrap="word", state="disabled", font=("Segoe UI", 10),
                              padx=6, pady=4, borderwidth=1, relief="solid", height=8, background="#fbfbf7")
        ascroll = ttk.Scrollbar(answers, command=self.answer.yview)
        self.answer.config(yscrollcommand=ascroll.set)
        ascroll.pack(side="right", fill="y")
        self.answer.pack(side="left", fill="both", expand=True)
        self.answer.tag_config("q", foreground="#1a5fb4", font=("Segoe UI", 9, "bold"), spacing1=6)
        self.answer.tag_config("meta", foreground="#999", font=("Segoe UI", 8))
        self.answer.tag_config("err", foreground="#b00")
        self._answer_write("Ask about the meeting any time. It reads the live transcript, plus your notes folder if one is set "
                           "when it needs project context. Changing the model starts a fresh session.\n", "meta")
        return frame

    def attach(self, path: Path, meeting_name: str):
        """Point the viewer at a recording. A new recording starts the view
        and the companion session over."""
        if path == self.path:
            return
        self.path, self.pos, self.partial = path, 0, b""
        self.meeting_name = meeting_name
        self._set_text("")
        if not path.exists():
            self._append_note("Nothing yet. Lines appear here once the live transcript is on "
                              "(about 15 seconds after it starts).")
        self.close_companion()

    def show(self, path: Path, meeting_name: str):
        self.attach(path, meeting_name)
        self.win.deiconify()
        self.win.lift()

    # --- companion ---

    def close_companion(self):
        if self.companion is not None:
            self.companion.close()
            self.companion = None
        self._set_busy(False)

    def _on_model_changed(self, event=None):
        if self.companion is not None and self.companion.model_label != self.model_var.get():
            self.close_companion()
            self._answer_write(f"Switched to {self.model_var.get()}; the next question starts a fresh session.\n",
                               "meta")

    def _ask_typed(self):
        q = self.question_var.get().strip()
        if q:
            self.question_var.set("")
            self.ask(q, q)

    def ask(self, label: str, question: str):
        if self.path is None:
            return
        if self.companion is not None and self.companion.busy:
            return
        if not self.path.exists():
            self._answer_write("\nNo live transcript yet. Tick \"Live transcript\" in the recorder; "
                               "it catches up on everything said so far in a few seconds.\n", "err")
            return
        if self.companion is None:
            self.companion = Companion(self.model_var.get(), self.meeting_name, self.path)
        self._answer_write(f"\n{label}", "q")
        self._answer_write(f"   {self.companion.model_label} · {time.strftime('%H:%M')} · thinking...\n", "meta")
        self._asked_at = time.time()
        self._set_busy(True)
        self.companion.ask(question, label=label)

    def _set_busy(self, busy: bool):
        state = "disabled" if busy else "normal"
        for b in self.ask_buttons:
            b.config(state=state)
        self.model_combo.config(state="disabled" if busy else "readonly")

    def _answer_write(self, s: str, tag: str | None = None):
        self.answer.config(state="normal")
        self.answer.insert("end", s, tag) if tag else self.answer.insert("end", s)
        self.answer.config(state="disabled")
        self.answer.see("end")

    def _poll_answers(self):
        try:
            if self.companion is not None:
                while True:
                    kind, payload = self.companion.events.get_nowait()
                    if kind == "text":
                        self._answer_write(payload)
                    elif kind == "done":
                        self._answer_write(f"\n({time.time() - self._asked_at:.0f}s)\n", "meta")
                        self._set_busy(False)
                    elif kind == "error":
                        self._answer_write(f"\n{payload}\n", "err")
                        self._set_busy(False)
        except queue.Empty:
            pass
        except Exception as e:
            print(f"[viewer] {e}")
        self.win.after(100, self._poll_answers)

    def _set_text(self, s: str):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", s)
        self.text.config(state="disabled")

    def _append_note(self, s: str):
        self.text.config(state="normal")
        self.text.insert("end", s + "\n", "note")
        self.text.config(state="disabled")

    def _poll(self):
        try:
            if self.path is not None and self.path.exists():
                with open(self.path, "rb") as f:
                    f.seek(self.pos)
                    data = f.read()
                if data:
                    if self.pos == 0:
                        self._set_text("")  # drop the "nothing yet" placeholder
                    self.pos += len(data)
                    data = self.partial + data
                    complete, _, self.partial = data.rpartition(b"\n")
                    if complete:
                        self._append_lines(complete.decode("utf-8", errors="replace").splitlines())
        except Exception as e:
            print(f"[viewer] {e}")
        self.win.after(1000, self._poll)

    def _append_lines(self, lines: list[str]):
        at_bottom = self.text.yview()[1] >= 0.999  # don't yank the view if you've scrolled up to read
        self.text.config(state="normal")
        for line in lines:
            m = self.LINE_RE.match(line)
            if m:
                when, label, said = m.groups()
                self.text.insert("end", when + "  ", "time")
                self.text.insert("end", label + ": ", "you" if label == "You" else "them")
                self.text.insert("end", said + "\n")
            elif line.strip() and not line.startswith("# "):
                self.text.insert("end", line.strip("_ ") + "\n", "note")
        self.text.config(state="disabled")
        if at_bottom:
            self.text.see("end")


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Meeting Recorder")
        root.geometry("440x610")
        root.resizable(False, False)

        self.recorder: DualRecorder | None = None
        self.whisper_model: WhisperModel | None = None  # lazy-loaded on first stop
        self.preview_monitors: tuple[LevelMonitor, LevelMonitor] | None = None  # (mic, sys) while previewing
        self.live_proc: subprocess.Popen | None = None  # live_transcribe.py, while recording
        self.live_session_dir: Path | None = None  # current (or last) recording, for the viewer
        self.live_viewer: LiveViewer | None = None
        self.live_meeting_name = "meeting"

        pad = {"padx": 12, "pady": 8}

        name_frame = ttk.Frame(root)
        name_frame.pack(fill="x", **pad)
        ttk.Label(name_frame, text="Meeting name:").pack(side="left")
        self.name_var = tk.StringVar(value="meeting")
        ttk.Entry(name_frame, textvariable=self.name_var).pack(side="left", fill="x", expand=True, padx=(8, 0))

        device_frame = ttk.Frame(root)
        device_frame.pack(fill="x", **pad)
        device_frame.columnconfigure(1, weight=1)

        ttk.Label(device_frame, text="Mic source:").grid(row=0, column=0, sticky="w")
        self.mic_device_var = tk.StringVar()
        self.mic_combo = ttk.Combobox(device_frame, textvariable=self.mic_device_var, state="readonly")
        self.mic_combo.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=2)
        self.mic_combo.bind("<<ComboboxSelected>>", self._on_device_choice_changed)

        ttk.Label(device_frame, text="System audio:").grid(row=1, column=0, sticky="w")
        self.sys_device_var = tk.StringVar()
        self.sys_combo = ttk.Combobox(device_frame, textvariable=self.sys_device_var, state="readonly")
        self.sys_combo.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=2)
        self.sys_combo.bind("<<ComboboxSelected>>", self._on_device_choice_changed)

        self.preview_btn = ttk.Button(device_frame, text="Test Sources", command=self.on_toggle_preview, width=14)
        self.preview_btn.grid(row=0, column=2, rowspan=2, padx=(8, 0))

        self._load_devices()

        # Read at Stop time, not Start, so a wrong pick can be fixed mid-meeting.
        options_frame = ttk.Frame(root)
        options_frame.pack(fill="x", padx=12, pady=(0, 4))
        ttk.Label(options_frame, text="Meeting type:").grid(row=0, column=0, sticky="w")
        self.in_person_var = tk.BooleanVar(value=False)
        ttk.Radiobutton(options_frame, text="Online", variable=self.in_person_var, value=False).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Radiobutton(options_frame, text="In person (one mic)", variable=self.in_person_var, value=True).grid(
            row=0, column=2, sticky="w", padx=(8, 0))
        self.to_vault_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options_frame, text="Copy to my notes folder + auto-write meeting note",
                        variable=self.to_vault_var).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        # Unlike the two options above, this one acts immediately mid-meeting.
        self.live_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options_frame, text="Live transcript (for catching up; works mid-meeting)",
                        variable=self.live_var, command=self.on_live_toggled).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        self.live_status_var = tk.StringVar(value="")
        ttk.Label(options_frame, textvariable=self.live_status_var, foreground="#666", wraplength=400).grid(
            row=3, column=0, columnspan=3, sticky="w")

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(root, textvariable=self.status_var, font=("Segoe UI", 11, "bold")).pack(**pad)

        meter_frame = ttk.Frame(root)
        meter_frame.pack(fill="x", padx=12, pady=(0, 8))
        meter_frame.columnconfigure(1, weight=1)
        ttk.Label(meter_frame, text="Mic:", width=8).grid(row=0, column=0, sticky="w")
        self.mic_meter = ttk.Progressbar(meter_frame, maximum=100)
        self.mic_meter.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=2)
        ttk.Label(meter_frame, text="System:", width=8).grid(row=1, column=0, sticky="w")
        self.sys_meter = ttk.Progressbar(meter_frame, maximum=100)
        self.sys_meter.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=2)

        btn_frame = ttk.Frame(root)
        btn_frame.pack(**pad)

        self.start_btn = ttk.Button(btn_frame, text="Start Recording", command=self.on_start, width=16)
        self.start_btn.grid(row=0, column=0, padx=4)

        self.pause_btn = ttk.Button(btn_frame, text="Pause", command=self.on_pause_resume, width=16, state="disabled")
        self.pause_btn.grid(row=0, column=1, padx=4)

        self.stop_btn = ttk.Button(btn_frame, text="Stop && Save", command=self.on_stop, width=16, state="disabled")
        self.stop_btn.grid(row=0, column=2, padx=4)

        self.upload_btn = ttk.Button(root, text="Upload Audio File...", command=self.on_upload, width=24)
        self.upload_btn.pack(pady=(0, 4))

        self.live_btn = ttk.Button(root, text="Live Transcript + Companion", command=self.on_show_live, width=28,
                                   state="disabled")
        self.live_btn.pack(pady=(0, 4))

        self.result_var = tk.StringVar(value="")
        result_label = ttk.Label(root, textvariable=self.result_var, wraplength=380, foreground="#0a6")
        result_label.pack(**pad)

        root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _load_devices(self):
        self.mic_devices = [(None, "Auto-detect")]
        self.sys_devices = [(None, "Auto-detect")]
        try:
            mics, loopbacks = list_available_devices()
            self.mic_devices += [(d["index"], d["name"]) for d in mics]
            self.sys_devices += [(d["index"], d["name"]) for d in loopbacks]
        except Exception as e:
            # Non-fatal -- auto-detect alone still works, just without a picker.
            print(f"[app] could not list audio devices, using auto-detect only: {e}")

        self.mic_combo["values"] = [name for _, name in self.mic_devices]
        self.mic_combo.current(0)
        self.sys_combo["values"] = [name for _, name in self.sys_devices]
        self.sys_combo.current(0)

    def _selected_mic_index(self):
        return self.mic_devices[self.mic_combo.current()][0]

    def _selected_sys_index(self):
        return self.sys_devices[self.sys_combo.current()][0]

    def _on_device_choice_changed(self, event=None):
        if self.preview_monitors is not None:
            self._stop_preview()
            self._start_preview()

    def on_toggle_preview(self):
        if self.preview_monitors is not None:
            self._stop_preview()
        else:
            self._start_preview()

    def _start_preview(self):
        try:
            mic_device, sys_device = resolve_preview_devices(
                self._selected_mic_index(), self._selected_sys_index()
            )
            mic_monitor = LevelMonitor(mic_device)
            sys_monitor = LevelMonitor(sys_device)
            mic_monitor.start()
            sys_monitor.start()
        except Exception as e:
            messagebox.showerror("Preview failed", str(e))
            return
        self.preview_monitors = (mic_monitor, sys_monitor)
        self.preview_btn.config(text="Stop Test")
        self.status_var.set("Previewing -- talk / play audio to check levels")
        self._poll_preview_levels()

    def _stop_preview(self):
        if self.preview_monitors is None:
            return
        for monitor in self.preview_monitors:
            monitor.stop()
        self.preview_monitors = None
        self.preview_btn.config(text="Test Sources")
        self.mic_meter["value"] = 0
        self.sys_meter["value"] = 0
        if self.recorder is None:
            self.status_var.set("Ready")

    def _poll_preview_levels(self):
        if self.preview_monitors is None:
            return  # stopped -- don't reschedule
        mic_monitor, sys_monitor = self.preview_monitors
        self.mic_meter["value"] = mic_monitor.level * 100
        self.sys_meter["value"] = sys_monitor.level * 100
        self.root.after(80, self._poll_preview_levels)

    def on_start(self):
        self._stop_preview()
        slug = self.name_var.get().strip() or "meeting"
        try:
            self.recorder = DualRecorder(slug)
            self.recorder.start(
                mic_device_index=self._selected_mic_index(),
                sys_device_index=self._selected_sys_index(),
            )
        except Exception as e:
            messagebox.showerror("Failed to start", str(e))
            return

        self.status_var.set("Recording...")
        self.result_var.set(f"Mic: {self.recorder.mic_device_name}\nSystem: {self.recorder.sys_device_name}")
        self.live_session_dir = self.recorder.session_dir
        self.live_meeting_name = slug
        if self.live_viewer is not None:
            self.live_viewer.attach(self.live_session_dir / "live.md", slug)
        self.live_btn.config(state="normal")
        if self.live_var.get():
            self._start_live()
        else:
            self.live_status_var.set("Live transcript: off (tick the box any time to start)")
        self.start_btn.config(state="disabled")
        self.pause_btn.config(state="normal", text="Pause")
        self.stop_btn.config(state="normal")
        self.upload_btn.config(state="disabled")
        self.mic_combo.config(state="disabled")
        self.sys_combo.config(state="disabled")
        self.preview_btn.config(state="disabled")
        self._poll_levels()

    def on_live_toggled(self):
        """The box works any time. Outside a recording it only sets whether
        the next Start launches the live transcript."""
        if self.recorder is None:
            return
        if self.live_var.get():
            self._start_live()
        else:
            self._stop_live()
            self.live_status_var.set("Live transcript: off (tick again to resume and fill the gap)")

    def _start_live(self):
        """Launch live_transcribe.py as a separate, lower-priority process.
        Anything going wrong here is reported, never raised: the recording
        is already running and must keep running."""
        if self.recorder is None or not self.live_var.get():
            return  # stopped or unticked while waiting below
        if self.live_proc is not None and self.live_proc.poll() is None:
            # A previous run is still writing its last lines; two at once
            # would both write live.md. Wait for it.
            self.live_status_var.set("Live transcript: waiting for the previous run to finish...")
            self.root.after(1000, self._start_live)
            return
        session_dir = self.recorder.session_dir
        try:
            (session_dir / "live.stop").unlink(missing_ok=True)
            python = Path(sys.executable)
            if python.name.lower() == "pythonw.exe":  # launched from the .bat
                python = python.with_name("python.exe")
            log = open(session_dir / "live.log", "a", encoding="utf-8")
            flags = 0
            if os.name == "nt":
                flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
            cmd = [str(python), "-u", str(Path(__file__).parent / "live_transcribe.py"), str(session_dir),
                   "--parent-pid", str(os.getpid())]
            if self.in_person_var.get():
                cmd.append("--in-person")
            self.live_proc = subprocess.Popen(cmd, cwd=str(Path(__file__).parent), stdin=subprocess.DEVNULL,
                                              stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
            self.live_status_var.set("Live transcript: on (first lines in ~15s)")
            self._watch_live(self.live_proc)
        except Exception as e:
            self.live_proc = None
            self.live_var.set(False)
            self.live_status_var.set(f"Live transcript failed to start ({e}); recording is fine")

    def _watch_live(self, proc: subprocess.Popen):
        """Notice if the live process dies on its own mid-recording, so the
        box doesn't claim it's still on."""
        if proc is not self.live_proc or self.recorder is None:
            return  # replaced, unticked, or recording over
        if proc.poll() is None:
            self.root.after(2000, self._watch_live, proc)
            return
        if self.live_var.get():
            self.live_var.set(False)
            self.live_status_var.set("Live transcript stopped unexpectedly (see live.log); "
                                     "recording is fine. Tick to retry.")

    def _stop_live(self):
        """Tell the live process to finish its last window and exit. Doesn't
        wait for it; keeps the handle so a quick re-tick waits its turn."""
        if self.live_session_dir is not None:
            try:
                (self.live_session_dir / "live.stop").touch()
            except Exception:
                pass

    def on_show_live(self):
        if self.live_session_dir is None:
            return
        if self.live_viewer is None:
            self.live_viewer = LiveViewer(self.root, self.live_status_var)
        self.live_viewer.show(self.live_session_dir / "live.md", self.live_meeting_name)

    def _poll_levels(self):
        if self.recorder is None:
            self.mic_meter["value"] = 0
            self.sys_meter["value"] = 0
            return  # recording ended -- stop rescheduling, meters settle at 0
        mic_level, sys_level = self.recorder.get_levels()
        self.mic_meter["value"] = mic_level * 100
        self.sys_meter["value"] = sys_level * 100
        self.root.after(80, self._poll_levels)

    def on_pause_resume(self):
        if not self.recorder:
            return
        if self.recorder.is_paused():
            self.recorder.resume()
            self.status_var.set("Recording...")
            self.pause_btn.config(text="Pause")
        else:
            self.recorder.pause()
            self.status_var.set("Paused")
            self.pause_btn.config(text="Resume")

    def on_stop(self):
        if not self.recorder:
            return
        mic_path, sys_path = self.recorder.stop()
        self.recorder = None
        self._stop_live()
        if self.live_var.get():
            self.live_status_var.set("Live transcript: writing its last lines, then done")

        self.start_btn.config(state="normal")
        self.pause_btn.config(state="disabled")
        self.stop_btn.config(state="disabled")
        self.upload_btn.config(state="disabled")
        self.mic_combo.config(state="readonly")
        self.sys_combo.config(state="readonly")
        self.preview_btn.config(state="normal")
        self.status_var.set("Transcribing... (this can take a minute)")

        in_person = self.in_person_var.get()
        to_vault = self.to_vault_var.get()
        threading.Thread(target=self._transcribe_and_report, args=(mic_path, sys_path, in_person, to_vault),
                         daemon=True).start()

    def _transcribe_and_report(self, mic_path, sys_path, in_person, to_vault):
        try:
            if self.whisper_model is None:
                self.whisper_model = load_whisper_model(FINAL_MODEL)

            markdown, diarize_error, had_token = build_transcript(
                self.whisper_model, mic_path, sys_path, in_person=in_person
            )
            markdown += companion_section(mic_path.parent)
            out_path = mic_path.parent / "transcript.md"
            out_path.write_text(markdown, encoding="utf-8")

            vault_dest = copy_to_vault(out_path) if to_vault else None
            whisper_device = self.whisper_model.model.device

            self.root.after(0, self._on_transcribe_done, out_path, vault_dest, diarize_error, had_token, whisper_device, None)
        except Exception as e:
            self.root.after(0, self._on_transcribe_done, None, None, None, False, None, str(e))
        finally:
            self._release_model()

    def _release_model(self):
        """Give the post-meeting model's GPU memory back (about 4 GB for large-v3) instead of holding it until the app closes."""
        self.whisper_model = None
        gc.collect()

    def _on_transcribe_done(self, out_path, vault_dest, diarize_error, had_token, whisper_device, error):
        self.upload_btn.config(state="normal")
        if error:
            self.status_var.set("Transcription failed")
            self.result_var.set(f"Error: {error}")
            return
        self.status_var.set("Done")
        msg = f"Saved: {out_path}\n{self._vault_line(vault_dest)}\nWhisper ran on: {whisper_device}"
        if diarize_error:
            msg += f"\n\nDiarization failed (speakers not split): {diarize_error}"
        elif not had_token:
            msg += "\n\nNo HF token found (checked env var + hf_token.txt) -- speakers not split"
        self.result_var.set(msg)
        try:
            os.startfile(out_path)
        except Exception:
            pass

    def on_upload(self):
        path = filedialog.askopenfilename(
            title="Select a meeting audio file",
            filetypes=AUDIO_FILETYPES,
        )
        if not path:
            return

        audio_path = Path(path)
        self.start_btn.config(state="disabled")
        self.upload_btn.config(state="disabled")
        self.status_var.set(f"Transcribing {audio_path.name}... (this can take a while)")
        self.result_var.set("")

        to_vault = self.to_vault_var.get()
        threading.Thread(target=self._upload_and_report, args=(audio_path, to_vault), daemon=True).start()

    def _upload_and_report(self, audio_path: Path, to_vault: bool):
        try:
            out_path = new_upload_output_path(audio_path.stem)
            out_path, vault_dest, diarize_error, had_token = transcribe_upload(
                audio_path, out_path, whisper_model=self.whisper_model, to_vault=to_vault
            )
            self.root.after(0, self._on_upload_done, out_path, vault_dest, diarize_error, had_token, None)
        except Exception as e:
            self.root.after(0, self._on_upload_done, None, None, None, False, str(e))
        finally:
            self._release_model()

    def _on_upload_done(self, out_path, vault_dest, diarize_error, had_token, error):
        self.start_btn.config(state="normal")
        self.upload_btn.config(state="normal")
        if error:
            self.status_var.set("Transcription failed")
            self.result_var.set(f"Error: {error}")
            return
        self.status_var.set("Done")
        msg = f"Saved: {out_path}\n{self._vault_line(vault_dest)}"
        if diarize_error:
            msg += f"\n\nDiarization failed (no speaker labels): {diarize_error}"
        elif not had_token:
            msg += "\n\nNo HF token found (checked env var + hf_token.txt) -- no speaker labels"
        self.result_var.set(msg)
        try:
            os.startfile(out_path)
        except Exception:
            pass

    @staticmethod
    def _vault_line(vault_dest):
        if vault_dest is None:
            return "Kept local only (no copy, no auto note)"
        return f"Also copied to: {vault_dest} (auto note running if it is on)"

    def on_close(self):
        self._stop_preview()
        if self.recorder:
            self.recorder.stop()
        self._stop_live()
        if self.live_viewer is not None:
            self.live_viewer.close_companion()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
