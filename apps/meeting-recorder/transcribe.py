"""
Transcribes the two WAV files record.py produces into one speaker-labeled
markdown transcript: "You" for the mic file, "Meeting (SPEAKER_NN)" for the
system file, with real speaker separation inside "Meeting" via pyannote.

Setup (one-time):
    1. Create a free account at https://huggingface.co/join
    2. Accept the model terms on all three (dependencies of the pipeline):
       - https://huggingface.co/pyannote/speaker-diarization-3.1
       - https://huggingface.co/pyannote/segmentation-3.0
       - https://huggingface.co/pyannote/speaker-diarization-community-1
    3. Create a read-access token at https://huggingface.co/settings/tokens
    4. Either set it: setx HF_TOKEN "hf_your_token_here"  (new terminal after this)
       or drop it in a local hf_token.txt file next to this script (one line,
       just the token) -- the fallback that actually works when launched by
       double-clicking the .bat, since Explorer doesn't pick up setx changes
       until it restarts.

Without a token, diarization is skipped and the whole system-audio track is
just labeled "Meeting" (no per-speaker split) -- still useful, just coarser.

In-person meetings (--in-person, or the GUI's "In person" option): everyone
is on the mic track, so the mic gets diarized instead and every voice comes
out as "Room (SPEAKER_NN)" -- you are one of them, there's no "You" line.
Anything on the system track (a remote attendee in a hybrid meeting) is
still transcribed and labeled "Meeting" as usual.

Usage:
    python transcribe.py <mic.wav> <system.wav> [--out transcript.md] [--in-person] [--no-vault]

--no-vault keeps the transcript local only: no copy into the raw-transcripts
folder and no auto transcript-note run (both are off anyway unless set in the
config).
"""

import argparse
import os
import re
import shutil
from pathlib import Path

from faster_whisper import WhisperModel

import config
from gpu_support import FINAL_MODEL, load_whisper_model
from vocab import apply_fixes, hotwords

# Where finished transcripts are copied (config: rawTranscriptsDir) and the notes folder the auto note runs in.
# Keep the raw folder outside any git-tracked notes folder.
VAULT_RAW_TRANSCRIPTS = config.RAW_TRANSCRIPTS_DIR
VAULT_ROOT = config.VAULT_ROOT


def get_hf_token():
    """Env var first (works when launched from a shell that has it), else a
    local token file (works regardless of Explorer's stale env on double-click)."""
    token = os.environ.get("HF_TOKEN")
    if token:
        return token
    token_file = Path(__file__).parent / "hf_token.txt"
    if token_file.exists():
        return token_file.read_text(encoding="utf-8").strip()
    return None


def is_test_meeting(name: str) -> bool:
    """A meeting named "test ..." (e.g. "Test", "test mic", "Test Meeting 2")
    is a trial run: it stays local, with no vault copy and no auto note.
    Takes a meeting name or a session folder name; "Testing protocol" isn't
    a test."""
    name = re.sub(r"^\d{4}-\d{2}-\d{2}[_ ]", "", name)  # session folders start with the date
    return re.match(r"\s*test\b", name, re.IGNORECASE) is not None


def copy_to_vault(out_path: Path) -> Path | None:
    """Copy the finished transcript into the raw-transcripts folder (config) and
    start the auto note if that is on. None (nothing copied) for a test meeting
    or when no folder is configured."""
    session_name = out_path.parent.name  # e.g. "2026-09-14_project-sync_14-05-30"
    if is_test_meeting(session_name):
        print(f"Test meeting ({session_name}): kept local, no copy or auto note.")
        return None
    if VAULT_RAW_TRANSCRIPTS is None:
        print("No rawTranscriptsDir in the config: transcript kept in the recording folder only.")
        return None
    VAULT_RAW_TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
    dest = VAULT_RAW_TRANSCRIPTS / f"{session_name}.md"
    shutil.copy2(out_path, dest)
    launch_auto_note(dest, out_path.parent / "auto_note.log")
    return dest


# Tools the headless transcript-note run may use without prompting. Bash is
# limited to python (the skill's helper scripts) and read-only git.
AUTO_NOTE_TOOLS = [
    "Read", "Write", "Edit", "Glob", "Grep", "Skill",
    "Bash(python *)", "Bash(git log *)", "Bash(git rev-parse *)", "Bash(git diff *)",
]


def launch_auto_note(vault_transcript: Path, log_path: Path):
    """Fire off a detached, headless `claude -p "/transcript-note <file>"` in
    the notes folder so the note gets written without being asked. Off unless
    autoNote is true in the config. Never blocks or fails the recording
    pipeline: any problem just goes to auto_note.log.
    Set MEETING_RECORDER_NO_AUTONOTE=1 to turn it off."""
    if not config.AUTO_NOTE or os.environ.get("MEETING_RECORDER_NO_AUTONOTE") == "1":
        return
    import subprocess

    claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    vault_root = VAULT_ROOT
    prompt = (
        f'/transcript-note "{vault_transcript}"\n\n'
        "This run was triggered automatically by the Meeting Recorder; nobody is "
        "watching. The file above is already the raw archive, so don't re-archive it. "
        "Use full note mode, make your own routing call, and don't ask questions. "
        "Don't commit or push."
    )
    try:
        log = open(log_path, "a", encoding="utf-8")
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        subprocess.Popen(
            [claude, "-p", prompt, "--model", "sonnet", "--permission-mode", "acceptEdits",
             *[arg for d in (config.AUTO_NOTE_EXTRA_DIRS or [VAULT_RAW_TRANSCRIPTS]) for arg in ("--add-dir", str(d))],
             "--allowedTools", *AUTO_NOTE_TOOLS],
            cwd=str(vault_root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        print(f"Auto note: started transcript-note in the background (log: {log_path})")
    except Exception as e:
        print(f"Auto note: couldn't start transcript-note ({e}); run /transcript-note manually.")


def transcribe_file(model: WhisperModel, path: Path, meeting: str | None = None):
    """Whisper with the vault's names and jargon as hotwords, then the fix
    list (vocab.py). `meeting` defaults to the session folder's name, whose
    title words (e.g. "Sam and Alex") go to the front of the hotwords.

    condition_on_previous_text is off because hotwords plus the previous
    window's text crowd Whisper's prompt: on an 8-minute clip it
    dropped about 200 of 1,170 words. Off, it kept them all and still got
    the names right (2026-10-06)."""
    words = hotwords(path.parent.name if meeting is None else meeting)
    segments, _info = model.transcribe(str(path), vad_filter=True, hotwords=words or None,
                                       condition_on_previous_text=not words)
    return [(seg.start, seg.end, apply_fixes(seg.text.strip())) for seg in segments if seg.text.strip()]


def load_waveform(path: Path):
    """Read a WAV file straight to a torch tensor (channels, samples), no
    FFmpeg/torchcodec needed -- avoids pyannote's default file decoder, which
    requires a native FFmpeg install this machine doesn't have."""
    import wave
    import numpy as np
    import torch

    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    audio = audio.reshape(-1, channels).T  # (channels, samples)
    return torch.from_numpy(audio), sample_rate


def load_waveform_any(path: Path):
    """Decode any audio format PyAV can read (mp3, m4a, mp4, ogg, wav, ...)
    to a mono torch tensor + sample rate. load_waveform() above only reads
    raw WAV via Python's `wave` module, which is fine for record.py's own
    output but not for an arbitrary uploaded file. PyAV bundles its own
    decoding libs (it's already a faster-whisper dependency), so this still
    doesn't need a system ffmpeg install.
    """
    import av
    import numpy as np
    import torch

    container = av.open(str(path))
    stream = container.streams.audio[0]
    sample_rate = stream.codec_context.sample_rate
    resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)

    chunks = []
    for frame in container.decode(stream):
        for rframe in resampler.resample(frame):
            arr = rframe.to_ndarray()
            if arr.size:
                chunks.append(arr)
    container.close()

    if not chunks:
        raise ValueError(f"no audio decoded from {path}")

    audio = np.concatenate(chunks, axis=1).astype(np.float32) / 32768.0
    return torch.from_numpy(audio), sample_rate


def diarize_file(path: Path, hf_token: str, loader=load_waveform):
    from pyannote.audio import Pipeline
    import torch

    from gpu_support import resolve_torch_device

    print("loading diarization model (first run downloads it, can take a while)...")
    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-3.1", token=hf_token
    )
    device = resolve_torch_device()
    pipeline.to(torch.device(device))
    print(f"[gpu] diarization running on {device}")
    waveform, sample_rate = loader(path)
    output = pipeline({"waveform": waveform, "sample_rate": sample_rate})
    annotation = output.speaker_diarization if hasattr(output, "speaker_diarization") else output
    turns = []
    for turn, _, speaker in annotation.itertracks(yield_label=True):
        turns.append((turn.start, turn.end, speaker))
    return turns


def label_for_time(turns, start, end):
    """Pick the diarization speaker with the most overlap with [start, end]."""
    best_speaker, best_overlap = None, 0.0
    for t_start, t_end, speaker in turns:
        overlap = min(end, t_end) - max(start, t_start)
        if overlap > best_overlap:
            best_overlap, best_speaker = overlap, speaker
    return best_speaker or "SPEAKER_UNKNOWN"


def fmt_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def build_transcript(model: WhisperModel, mic_path: Path, sys_path: Path, in_person=False):
    """Transcribe + diarize a mic/system recording pair into transcript
    markdown. Online (default): mic is "You", system audio is diarized into
    "Meeting (SPEAKER_NN)". In person: the mic carries the whole room, so it's
    the track that gets diarized, into "Room (SPEAKER_NN)".

    Returns (markdown, diarize_error, had_token). Diarization failures never
    raise -- the transcript just falls back to coarser labels."""
    hf_token = get_hf_token()
    diarize_errors = []

    def diarize(path, what):
        if not hf_token:
            return []
        print(f"diarizing {what}...")
        try:
            turns = diarize_file(path, hf_token)
            speakers = sorted(set(s for _, _, s in turns))
            print(f"  found {len(speakers)} speaker(s): {', '.join(speakers)}")
            return turns
        except Exception as e:
            print(f"  diarization failed ({e})")
            diarize_errors.append(f"{what}: {e}")
            return []

    if not hf_token:
        print("no HF_TOKEN set -- skipping per-speaker diarization")

    print("transcribing mic...")
    mic_segments = transcribe_file(model, mic_path)
    print(f"  {len(mic_segments)} segments")

    print("transcribing system audio...")
    sys_segments = transcribe_file(model, sys_path)
    print(f"  {len(sys_segments)} segments")

    rows = []
    if in_person:
        mic_turns = diarize(mic_path, "mic (in-person room)") if mic_segments else []
        for start, end, text in mic_segments:
            label = f"Room ({label_for_time(mic_turns, start, end)})" if mic_turns else "Room"
            rows.append((start, label, text))
        # Usually silent in person; only diarize if there's actually a remote voice.
        sys_turns = diarize(sys_path, "system audio") if sys_segments else []
    else:
        for start, end, text in mic_segments:
            rows.append((start, "You", text))
        sys_turns = diarize(sys_path, "system audio (separating meeting speakers)") if sys_segments else []
    for start, end, text in sys_segments:
        label = f"Meeting ({label_for_time(sys_turns, start, end)})" if sys_turns else "Meeting"
        rows.append((start, label, text))

    rows.sort(key=lambda r: r[0])

    lines = ["# Transcript\n"]
    if in_person:
        lines.append(
            f"_Recorded in person on one mic: every \"Room\" speaker, including {config.USER_NAME}, "
            "came from the same track, so none of them is labeled \"You\"._"
        )
    for start, speaker, text in rows:
        lines.append(f"**[{fmt_time(start)}] {speaker}:** {text}")

    diarize_error = "; ".join(diarize_errors) or None
    return "\n\n".join(lines), diarize_error, hf_token is not None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mic_wav")
    parser.add_argument("system_wav")
    parser.add_argument("--out", default=None)
    parser.add_argument("--model", default=FINAL_MODEL, help="whisper model size: tiny/base/small/medium/large-v3")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"],
                         help="auto (default): use CUDA if it actually works, else CPU")
    parser.add_argument("--in-person", action="store_true",
                        help="everyone was on the mic: diarize the mic track instead of system audio")
    parser.add_argument("--no-vault", action="store_true",
                        help="keep the transcript local: don't copy to the vault or run transcript-note")
    args = parser.parse_args()

    mic_path = Path(args.mic_wav)
    sys_path = Path(args.system_wav)
    out_path = Path(args.out) if args.out else mic_path.parent / "transcript.md"

    model = load_whisper_model(args.model, args.device)
    markdown, _diarize_error, _had_token = build_transcript(model, mic_path, sys_path, args.in_person)

    out_path.write_text(markdown, encoding="utf-8")
    print(f"\nwrote {out_path}")

    if args.no_vault:
        print("vault copy + auto note skipped (--no-vault)")
    else:
        vault_dest = copy_to_vault(out_path)
        if vault_dest:
            print(f"copied to vault: {vault_dest}")


if __name__ == "__main__":
    main()
