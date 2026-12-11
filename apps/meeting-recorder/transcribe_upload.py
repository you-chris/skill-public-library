"""
Transcribes a single pre-recorded audio file -- a meeting recorded on your
phone, in Zoom/Teams, or anywhere else other than record.py/app.py -- into
a speaker-labeled markdown transcript, same as the live recorder produces.

Unlike transcribe.py's two-track pipeline (mic vs. system audio), there's
only one track here, so diarization runs on the whole file and every speaker
just gets a raw SPEAKER_NN label -- there's no "You" to split out.

Whisper decodes the file directly regardless of format (faster-whisper uses
PyAV internally, so mp3/m4a/mp4/wav/etc. all work with no extra setup).
Diarization needs an explicit waveform tensor, so this uses
transcribe.load_waveform_any() (also PyAV-based) instead of the WAV-only
load_waveform() the two-track pipeline uses.

Usage:
    python transcribe_upload.py <audio_file> [--name meeting-name] [--out transcript.md] [--no-vault]

--no-vault keeps the transcript local only: no copy into the raw-transcripts folder
and no auto transcript-note run.
"""

import argparse
import time
from pathlib import Path

from transcribe import (
    copy_to_vault,
    diarize_file,
    fmt_time,
    get_hf_token,
    label_for_time,
    load_waveform_any,
    transcribe_file,
)
from gpu_support import FINAL_MODEL, load_whisper_model

UPLOADS_DIR = Path(__file__).parent / "recordings" / "uploads"


def new_upload_output_path(slug: str) -> Path:
    """Session folder + transcript.md path, named like record.py's own
    sessions so copy_to_vault's folder-name-as-filename convention matches."""
    timestamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    session_dir = UPLOADS_DIR / f"{slug}_{timestamp}"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir / "transcript.md"


def transcribe_upload(audio_path: Path, out_path: Path, model_size=FINAL_MODEL, device="auto", whisper_model=None,
                      to_vault=True):
    model = whisper_model or load_whisper_model(model_size, device)

    print(f"transcribing {audio_path.name}...")
    segments = transcribe_file(model, audio_path, meeting=audio_path.stem)
    print(f"  {len(segments)} segments")

    hf_token = get_hf_token()
    turns = []
    diarize_error = None
    if hf_token:
        print("diarizing (separating speakers)...")
        try:
            turns = diarize_file(audio_path, hf_token, loader=load_waveform_any)
            speakers = sorted(set(s for _, _, s in turns))
            print(f"  found {len(speakers)} speaker(s): {', '.join(speakers)}")
        except Exception as e:
            diarize_error = str(e)
            print(f"  diarization failed ({e}) -- writing without speaker labels")
    else:
        print("no HF_TOKEN set -- skipping diarization")

    lines = ["# Transcript\n"]
    for start, end, text in segments:
        speaker = label_for_time(turns, start, end) if turns else None
        prefix = f"[{fmt_time(start)}] {speaker}:" if speaker else f"[{fmt_time(start)}]"
        lines.append(f"**{prefix}** {text}")

    out_path.write_text("\n\n".join(lines), encoding="utf-8")
    print(f"\nwrote {out_path}")

    vault_dest = None
    if to_vault:
        vault_dest = copy_to_vault(out_path)
        print(f"copied: {vault_dest}")
    else:
        print("vault copy + auto note skipped")
    return out_path, vault_dest, diarize_error, hf_token is not None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio_file")
    parser.add_argument("--name", default=None, help="session name; defaults to the audio file's stem")
    parser.add_argument("--out", default=None)
    parser.add_argument("--model", default=FINAL_MODEL, help="whisper model size: tiny/base/small/medium/large-v3")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--no-vault", action="store_true",
                        help="keep the transcript local: don't copy to the vault or run transcript-note")
    args = parser.parse_args()

    audio_path = Path(args.audio_file)
    if not audio_path.exists():
        print(f"file not found: {audio_path}")
        raise SystemExit(2)

    slug = args.name or audio_path.stem
    out_path = Path(args.out) if args.out else new_upload_output_path(slug)

    transcribe_upload(audio_path, out_path, args.model, args.device, to_vault=not args.no_vault)


if __name__ == "__main__":
    main()
