"""Look at a screen recording before writing its spec.

    python frames.py info <video>
    python frames.py sheets <video> <out_dir> [--every 2] [--cols 3] [--rows 4]
    python frames.py grab <video> <out_dir> <t> [<t> ...] [--crop x,y,w,h]
    python frames.py changes <video> --region x,y,w,h [--threshold 12]

sheets: timestamped contact sheets (one frame every N seconds) to read with the Read tool.
grab:   full-size frames (optionally cropped) at given seconds, to measure crops and highlight boxes.
changes: time ranges where a region's pixel spread jumps past a threshold, e.g. the app's empty title
         bar, which flags moments another window (chat app, file picker, OBS) covered it.
"""

import argparse
import subprocess  # noqa: S404 - runs ffmpeg/ffprobe with fixed argument lists
import sys
from pathlib import Path

ARIAL = "C\\:/Windows/Fonts/arial.ttf"


def run(cmd, binary=False):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=not binary, check=False)  # noqa: S603
    if r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd))[:800]}\n{r.stderr if not binary else r.stderr.decode(errors='ignore')}")
    return r.stdout


def box(s):
    vals = [int(v) for v in s.split(",")]
    if len(vals) != 4:
        raise argparse.ArgumentTypeError("expected x,y,w,h")
    return vals


def flagged_ranges(scores, threshold, fps):
    """Turn per-frame scores into (start, end) second ranges where score > threshold."""
    runs, start = [], None
    for i, s in enumerate(scores):
        if s > threshold and start is None:
            start = i
        elif s <= threshold and start is not None:
            runs.append((start / fps, i / fps))
            start = None
    if start is not None:
        runs.append((start / fps, len(scores) / fps))
    return runs


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("info")
    a.add_argument("video")
    a = sub.add_parser("sheets")
    a.add_argument("video")
    a.add_argument("out", type=Path)
    a.add_argument("--every", type=float, default=2)
    a.add_argument("--cols", type=int, default=3)
    a.add_argument("--rows", type=int, default=4)
    a = sub.add_parser("grab")
    a.add_argument("video")
    a.add_argument("out", type=Path)
    a.add_argument("times", nargs="+", type=float)
    a.add_argument("--crop", type=box)
    a = sub.add_parser("changes")
    a.add_argument("video")
    a.add_argument("--region", type=box, required=True)
    a.add_argument("--threshold", type=float, default=12)
    args = p.parse_args(argv)

    if args.cmd == "info":
        print(run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
                   "-of", "default=nw=1", args.video]))
    elif args.cmd == "sheets":
        args.out.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-v", "error", "-y", "-i", args.video, "-vf",
             f"fps=1/{args.every},scale=640:-1,drawtext=fontfile='{ARIAL}':text='%{{pts\\:hms}}':x=10:y=10:fontsize=28:"
             "fontcolor=yellow:box=1:boxcolor=black", args.out / "f_%04d.png"])
        run(["ffmpeg", "-v", "error", "-y", "-i", args.out / "f_%04d.png", "-vf", f"tile={args.cols}x{args.rows}",
             args.out / "sheet_%02d.png"])
        for f in args.out.glob("f_*.png"):
            f.unlink()
        print("\n".join(str(f) for f in sorted(args.out.glob("sheet_*.png"))))
    elif args.cmd == "grab":
        args.out.mkdir(parents=True, exist_ok=True)
        vf = ["-vf", "crop={2}:{3}:{0}:{1}".format(*args.crop)] if args.crop else []
        for t in args.times:
            out = args.out / f"t{t:08.2f}.png"
            run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", args.video, "-frames:v", "1", *vf, out])
            print(out)
    else:
        import numpy as np
        x, y, w, h = args.region
        fps = 10
        raw = run(["ffmpeg", "-v", "error", "-i", args.video, "-vf", f"fps={fps},crop={w}:{h}:{x}:{y},format=gray",
                   "-f", "rawvideo", "-"], binary=True)
        n = len(raw) // (w * h)
        frames = np.frombuffer(raw[: n * w * h], np.uint8).reshape(n, h, w).astype(float)
        for s, e in flagged_ranges(frames.std(axis=(1, 2)), args.threshold, fps):
            print(f"covered {s:.1f}-{e:.1f}s")


if __name__ == "__main__":
    main()
