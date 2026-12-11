"""
Soft-realtime transcript of a recording that's still in progress, for the
meeting companion ("what did I just miss?"). Writes live.md next to the
WAV files, about 10-15 seconds behind the conversation.

Runs as its own process (app.py launches it when the "Live transcript"
box is ticked), so the recorder never depends on it: if this crashes, runs
out of GPU memory, or is never started, mic.wav / system.wav and the
normal post-hoc transcript are untouched. It only ever reads the WAV
files, while DualRecorder is still writing them.

Speaker labels come from the tracks, not diarization: mic = "You", system
audio = "Them" (in person: mic = "Room"). The full diarized transcript
still comes from transcribe.py after Stop.

Can start at any point in a recording. It picks up from live.state (how
far a previous run got), or from the very start if there's none, and
works through the backlog in BACKLOG_STEP_SECONDS steps before settling
into real time. So ticking the box mid-meeting fills in everything said
so far, and unticking then reticking fills the gap.

Exits on its own when the session folder gets a live.stop file (app.py
writes it when the box is unticked or at Stop), or when the parent app
process is gone.

Usage:
    python live_transcribe.py <session_dir> [--parent-pid N] [--in-person] [--model large-v3-turbo]
"""

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

from gpu_support import LIVE_MODEL, load_whisper_model
from vocab import apply_fixes, hotwords

# Names and jargon Whisper garbles without a hint; set in main() from the
# session's meeting title and the vault (vocab.py).
VOCAB = ""

WAV_HEADER_BYTES = 44  # Python's wave module always writes a plain 44-byte PCM header
WHISPER_RATE = 16000
POLL_SECONDS = 4.0      # how often new audio is picked up once caught up
MIN_WINDOW_SECONDS = 6.0  # don't transcribe less than this, too little context
HOLDBACK_SECONDS = 1.5  # a segment ending this close to the window's end may be cut mid-word; keep it for next round
MAX_CARRY_SECONDS = 25.0  # past this, commit everything rather than let the window grow
BACKLOG_STEP_SECONDS = 60.0  # when catching up, read this much per pass so lines appear as it goes



def parent_alive(pid: int | None) -> bool:
    if pid is None:
        return True
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    # Not os.kill(pid, 0): on Windows that terminates the target process.
    import ctypes
    SYNCHRONIZE, WAIT_TIMEOUT = 0x00100000, 0x102
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(handle)


def read_wav_format(path: Path) -> tuple[int, int]:
    """(channels, sample_rate) from the header DualRecorder wrote at open."""
    with open(path, "rb") as f:
        header = f.read(WAV_HEADER_BYTES)
    channels = int.from_bytes(header[22:24], "little")
    rate = int.from_bytes(header[24:28], "little")
    return channels, rate


class TrackTail:
    """Follows one growing WAV file and hands back new audio as 16 kHz mono
    float32, keeping a carry-over buffer so words cut at a window edge get
    transcribed whole on the next pass."""

    def __init__(self, path: Path, label: str, offset: int = WAV_HEADER_BYTES):
        self.path = path
        self.label = label
        self.channels = None
        self.rate = None
        self.offset = offset
        self.buffer = np.zeros(0, dtype=np.float32)
        # Wall-clock time the end of self.buffer was spoken. Exact for
        # pauses after the backlog; a pause inside the backlog shifts the
        # backlog's earlier timestamps by its length.
        self.buffer_end_wall = time.time()
        self.behind = False  # more unread audio than one backlog step

    def pull(self) -> bool:
        """Read up to one backlog step of new audio. False if the file isn't there yet."""
        if not self.path.exists() or self.path.stat().st_size < WAV_HEADER_BYTES:
            return False
        if self.channels is None:
            self.channels, self.rate = read_wav_format(self.path)
        frame_bytes = 2 * self.channels
        bytes_per_second = frame_bytes * self.rate
        max_bytes = int(BACKLOG_STEP_SECONDS * bytes_per_second)
        with open(self.path, "rb") as f:
            f.seek(0, os.SEEK_END)
            available = f.tell() - self.offset
            f.seek(self.offset)
            data = f.read(min(available, max_bytes))
        usable = len(data) - (len(data) % frame_bytes)
        remaining = max(0, available - usable)
        self.behind = remaining > frame_bytes * self.rate  # over a second still unread
        if usable == 0:
            return True
        self.offset += usable
        self.buffer_end_wall = time.time() - remaining / bytes_per_second
        samples = np.frombuffer(data[:usable], dtype=np.int16).astype(np.float32) / 32768.0
        mono = samples.reshape(-1, self.channels).mean(axis=1)
        if self.rate != WHISPER_RATE:
            g = np.gcd(self.rate, WHISPER_RATE)
            mono = resample_poly(mono, WHISPER_RATE // g, self.rate // g).astype(np.float32)
        self.buffer = np.concatenate([self.buffer, mono])
        return True

    def seconds_buffered(self) -> float:
        return len(self.buffer) / WHISPER_RATE


def transcribe_window(model, track: TrackTail, final: bool) -> list[tuple[float, str]]:
    """Transcribe the track's buffer; return (wall_time, text) for each
    committed segment and keep the uncommitted tail in the buffer."""
    audio = track.buffer
    window = len(audio) / WHISPER_RATE
    segments, _info = model.transcribe(
        audio,
        language="en",
        vad_filter=True,
        beam_size=1,
        condition_on_previous_text=False,
        initial_prompt=VOCAB or None,
    )
    segments = [s for s in segments if s.text.strip()]

    commit_all = final or window >= MAX_CARRY_SECONDS
    committed, cut = [], None
    for seg in segments:
        if commit_all or seg.end <= window - HOLDBACK_SECONDS:
            committed.append((track.buffer_end_wall - (window - seg.start), apply_fixes(seg.text.strip())))
            cut = seg.end
        else:
            break

    if commit_all:
        track.buffer = np.zeros(0, dtype=np.float32)
    elif cut is not None:
        track.buffer = audio[int(cut * WHISPER_RATE):]
    elif not segments:
        # Silence (or nothing VAD calls speech): keep only a short tail in
        # case speech is just starting at the edge.
        track.buffer = audio[-int(HOLDBACK_SECONDS * WHISPER_RATE):]
    return committed


def load_state(state_path: Path) -> dict:
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state_path: Path, tracks: list[TrackTail]):
    """Byte offsets fully transcribed so far, so a later run resumes there.
    Only written after a final (commit-everything) pass, so it never points
    past audio sitting uncommitted in a carry buffer."""
    state = {t.path.name: t.offset for t in tracks}
    state_path.write_text(json.dumps(state), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session_dir", type=Path)
    parser.add_argument("--parent-pid", type=int, default=None)
    parser.add_argument("--in-person", action="store_true")
    parser.add_argument("--model", default=LIVE_MODEL)
    args = parser.parse_args()

    session_dir = args.session_dir
    global VOCAB
    VOCAB = hotwords(session_dir.name)
    out_path = session_dir / "live.md"
    stop_path = session_dir / "live.stop"
    state_path = session_dir / "live.state"

    state = load_state(state_path)
    tracks = [
        TrackTail(session_dir / "mic.wav", "Room" if args.in_person else "You",
                  state.get("mic.wav", WAV_HEADER_BYTES)),
        TrackTail(session_dir / "system.wav", "Meeting" if args.in_person else "Them",
                  state.get("system.wav", WAV_HEADER_BYTES)),
    ]

    model = load_whisper_model(args.model)
    print(f"[live] whisper on {model.model.device}; writing {out_path}", flush=True)

    first_run = not out_path.exists()
    with open(out_path, "a", encoding="utf-8") as out:
        if first_run:
            out.write(f"# Live transcript ({time.strftime('%Y-%m-%d %H:%M')})\n\n"
                      "_Soft-realtime, no diarization. The full transcript comes after Stop._\n\n")
        else:
            out.write(f"\n_Live transcript back on at {time.strftime('%H:%M:%S')}; "
                      "filling in what it missed._\n\n")
        out.flush()

        while True:
            stopping = stop_path.exists() or not parent_alive(args.parent_pid)
            tick = time.time()
            lines = []
            for track in tracks:
                if not track.pull():
                    continue
                if track.seconds_buffered() == 0:
                    continue
                if track.seconds_buffered() < MIN_WINDOW_SECONDS and not stopping:
                    continue
                try:
                    for when, text in transcribe_window(model, track, final=stopping):
                        lines.append((when, track.label, text))
                except Exception:
                    # One bad window shouldn't end the live transcript.
                    print(f"[live] {track.label} window failed:\n{traceback.format_exc()}", flush=True)
                    track.buffer = np.zeros(0, dtype=np.float32)

            for when, label, text in sorted(lines):
                out.write(f"[{time.strftime('%H:%M:%S', time.localtime(when))}] **{label}:** {text}\n")
            out.flush()

            if stopping:
                save_state(state_path, tracks)
                print("[live] stopped", flush=True)
                return
            if not any(t.behind for t in tracks):
                time.sleep(max(0.0, POLL_SECONDS - (time.time() - tick)))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
