"""Delete old meeting audio once its transcript exists. Transcripts and everything else are kept.

    python cleanup_audio.py                 # show what would go (nothing is deleted)
    python cleanup_audio.py --delete        # delete it
    python cleanup_audio.py --days 30       # keep audio for 30 days instead of 14

A recording folder (anything under recordings/ that holds a transcript.md) loses its audio files
(mic.wav, system.wav, uploaded audio) only when ALL of these hold:
  - the meeting is older than --days (date taken from the folder name, else its newest file),
  - transcript.md is there and not tiny (so a failed transcription never costs you the audio).
Notes, live transcripts, logs, companion Q&A and the transcript itself are never touched.
"""

import argparse
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO = {".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac", ".ogg", ".wma"}
MIN_TRANSCRIPT_BYTES = 200
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def meeting_time(folder: Path) -> float:
    """Start of the meeting: the date in the folder name, else the newest file in it."""
    m = DATE_RE.search(folder.name)
    if m:
        try:
            return time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, 0, 0, 0, -1))
        except (OverflowError, ValueError):
            pass
    return max((f.stat().st_mtime for f in folder.iterdir() if f.is_file()), default=time.time())


def plan(recordings: Path, days: float, now: float | None = None) -> tuple[list[Path], list[str]]:
    """(audio files to delete, folders kept because they have audio but no usable transcript)."""
    now = time.time() if now is None else now
    cutoff = now - days * 86400
    doomed, kept = [], []
    for folder in sorted({p.parent for p in recordings.rglob("*") if p.suffix.lower() in AUDIO}):
        audio = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO]
        if meeting_time(folder) >= cutoff:
            continue
        transcript = folder / "transcript.md"
        if transcript.is_file() and transcript.stat().st_size >= MIN_TRANSCRIPT_BYTES:
            doomed += audio
        else:
            kept.append(folder.name)
    return doomed, kept


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=float, default=14, help="keep audio this many days (default 14)")
    ap.add_argument("--dir", type=Path, default=HERE / "recordings", help="recordings folder")
    ap.add_argument("--delete", action="store_true", help="actually delete (default: only show)")
    args = ap.parse_args()
    if not args.dir.is_dir():
        print(f"No recordings folder at {args.dir}")
        return 0
    doomed, kept = plan(args.dir, args.days)
    size = sum(f.stat().st_size for f in doomed)
    folders = len({f.parent for f in doomed})
    print(f"{len(doomed)} audio files in {folders} meetings older than {args.days:g} days, {size / 1e9:.1f} GB.")
    if kept:
        print(f"Kept (old, but no usable transcript.md): {len(kept)} meetings")
        for name in kept:
            print("  " + name)
    if not args.delete:
        print("Nothing deleted. Run again with --delete to remove these audio files.")
        return 0
    for f in doomed:
        f.unlink()
    print(f"Deleted {len(doomed)} audio files ({size / 1e9:.1f} GB). Transcripts untouched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
