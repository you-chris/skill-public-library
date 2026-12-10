"""
CLI recorder: mic + system audio at once, into one dated session folder.

Usage:
    python record.py <slug>

    Recording starts immediately. Press Ctrl+C to stop cleanly.
    Writes recordings/<date>_<slug>_<time>/mic.wav and system.wav
"""

import sys
import time

from recorder_core import DualRecorder

BAR_WIDTH = 20


def _bar(level: float) -> str:
    filled = min(int(level * BAR_WIDTH), BAR_WIDTH)
    return "#" * filled + "-" * (BAR_WIDTH - filled)


def main():
    if len(sys.argv) < 2:
        print("usage: python record.py <slug>")
        sys.exit(2)
    slug = sys.argv[1]

    recorder = DualRecorder(slug)
    recorder.start()
    print(f"\nrecording -> {recorder.session_dir}")
    print("press Ctrl+C to stop\n")

    try:
        while True:
            mic_level, sys_level = recorder.get_levels()
            print(
                f"\rmic [{_bar(mic_level)}]  system [{_bar(sys_level)}]",
                end="",
                flush=True,
            )
            time.sleep(0.15)
    except KeyboardInterrupt:
        print("\nstopping...")

    mic_path, sys_path = recorder.stop()
    print(f"saved {mic_path.name} and {sys_path.name} in {mic_path.parent}")
    print(f"\nto transcribe:\n  python transcribe.py \"{mic_path}\" \"{sys_path}\"")


if __name__ == "__main__":
    main()
