"""Build a polished demo video from one screen recording and a JSON spec.

    python build.py <spec.json> <version> [--audio on|off] [--captions on|off] [--only <segment>]
                    [--voice en-US-AvaMultilingualNeural] [--rate +10%]

Each segment is a card (title or end), a still (one frame, zoomed) or a clip (time ranges, zoomed,
sped up to fit the narration). Every segment gets a step label, optional "You type" card, amber
highlight boxes, blurs, and burned-in captions. --audio on (default) speaks the narration with
edge-tts; --audio off makes a silent video whose captions are timed for reading.

Writes <output_dir>/<version name>.mp4 and a matching .srt; segment renders and the TTS cache go in
<work_dir>. Paths in the spec are relative to the spec file. See ../SKILL.md for the spec format.
"""

import argparse
import hashlib
import json
import subprocess  # noqa: S404 - runs ffmpeg/ffprobe/edge-tts with fixed argument lists
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
LEAD, GAP, TAIL = 0.45, 0.35, 0.7       # seconds before the first line, between lines, after the last
HOLD = 3.5                              # seconds a clip freezes on its last frame for hold_highlights
READ_CPS, READ_MIN = 15.0, 1.8          # silent mode: caption reading speed (chars/s) and minimum time
SPLIT_AT = 95                           # captions longer than this are shown in two timed parts
DEFAULT_VOICE, DEFAULT_RATE = "en-US-AvaMultilingualNeural", "+10%"

THEME = {"navy": (0, 45, 114), "accent": (104, 172, 229), "highlight": (255, 200, 69), "ink": (12, 16, 28)}
FONTS = {"reg": "C:/Windows/Fonts/segoeui.ttf", "semi": "C:/Windows/Fonts/seguisb.ttf",
         "bold": "C:/Windows/Fonts/segoeuib.ttf", "mono": "C:/Windows/Fonts/consola.ttf"}


# ---------------------------------------------------------------- helpers (pure, unit-tested)
def srt_time(x):
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def wrap(measure, text, maxw):
    """Greedy word wrap; measure(str) -> pixel width."""
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if measure(trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def split_caption(text, limit=SPLIT_AT):
    """Split a long line in two at the punctuation break nearest the middle (by characters), else mid-way."""
    if len(text) <= limit:
        return [text]
    words = text.split()
    ends, pos = [], 0
    for w in words:
        pos += len(w) + 1
        ends.append(pos)
    half = len(text) / 2
    breaks = [k for k in range(1, len(words)) if words[k - 1].endswith((",", ":", ";", ".", "?"))
              and len(text) * 0.25 <= ends[k - 1] <= len(text) * 0.75]
    cut = min(breaks, key=lambda k: abs(ends[k - 1] - half)) if breaks else min(range(1, len(words)), key=lambda k: abs(ends[k - 1] - half))
    return [" ".join(words[:cut]), " ".join(words[cut:])]


def read_time(text):
    return max(READ_MIN, len(text) / READ_CPS)


def lay_out_lines(durations):
    """Start/end times for each narration line plus the total length the lines need."""
    t, cues = LEAD, []
    for d in durations:
        cues.append((t, t + d))
        t += d + GAP
    return cues, (t - GAP + TAIL) if durations else LEAD + TAIL


def clip_timing(source_len, narration_len, hold):
    """Speed a clip up (never slow it down, max 8x) so it fits the narration; returns (speed, length)."""
    speed = round(min(max(1.0, source_len / max(narration_len - hold, 1.0)), 8.0), 2)
    return speed, max(narration_len, source_len / speed + hold)


def step_label(seg, steps):
    if seg.get("follow"):
        return f"FOLLOW-UP {seg['follow']}", seg["step"]
    if not seg.get("step"):
        return None
    if seg["step"] not in steps:
        raise ValueError(f"step {seg['step']!r} is not in this version's steps {steps}")
    return f"STEP {steps.index(seg['step']) + 1} OF {len(steps)}", seg["step"]


def to_out(crop, box):
    """Map a box in source pixels to output pixels for a given 16:9 crop (x, y, w, h)."""
    cx, cy, cw, _ = crop
    s = W / cw
    x0, y0, x1, y1 = box[:4]
    return ((x0 - cx) * s, (y0 - cy) * s, (x1 - cx) * s, (y1 - cy) * s)


def resolve_crop(spec, crop):
    return tuple(spec.get("crops", {}).get(crop, crop)) if isinstance(crop, str) else tuple(crop)


def validate(spec):
    """Return a list of problems with the spec (empty when it is usable)."""
    errs = []
    segs = spec.get("segments", {})
    for key in ("source", "segments", "versions"):
        if key not in spec:
            errs.append(f"missing top-level key: {key}")
    for sid, seg in segs.items():
        kind = seg.get("kind")
        if kind not in ("card", "still", "clip"):
            errs.append(f"{sid}: kind must be card, still or clip")
            continue
        if not seg.get("narration"):
            errs.append(f"{sid}: needs at least one narration line")
        if kind == "still" and "t" not in seg:
            errs.append(f"{sid}: a still needs t (seconds)")
        if kind == "clip" and not seg.get("ranges"):
            errs.append(f"{sid}: a clip needs ranges [[start, end], ...]")
        if kind != "card":
            crop = seg.get("crop")
            if crop is None:
                errs.append(f"{sid}: needs a crop")
            else:
                if isinstance(crop, str) and crop not in spec.get("crops", {}):
                    errs.append(f"{sid}: unknown crop preset {crop!r}")
                    continue
                _, _, cw, ch = resolve_crop(spec, crop)
                if abs(cw / ch - 16 / 9) > 0.02:
                    errs.append(f"{sid}: crop {cw}x{ch} is not 16:9")
    for vname, ver in spec.get("versions", {}).items():
        for sid in ver.get("segments", []):
            if sid not in segs:
                errs.append(f"version {vname}: unknown segment {sid}")
            elif segs[sid].get("step") and not segs[sid].get("follow") and segs[sid]["step"] not in ver.get("steps", []):
                errs.append(f"version {vname}: segment {sid} step {segs[sid]['step']!r} missing from steps")
        if "output" not in ver:
            errs.append(f"version {vname}: needs an output file name")
    return errs


# ---------------------------------------------------------------- shell
def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, check=False)  # noqa: S603
    if r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd))[:1500]}\n{r.stderr[-3000:]}")
    return r.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))


class Ctx:
    def __init__(self, spec_path, spec, args):
        self.spec, self.args = spec, args
        base = spec_path.parent
        self.src = (base / spec["source"]).resolve()
        self.out_dir = (base / spec.get("output_dir", ".")).resolve()
        self.work = (base / spec.get("work_dir", "work")).resolve()
        for d in (self.out_dir, self.work / "tts", self.work / "frames"):
            d.mkdir(parents=True, exist_ok=True)
        theme = spec.get("theme", {})
        self.c = {k: tuple(theme.get(k, v)) for k, v in THEME.items()}
        self.voice, self.rate = args.voice, args.rate

    def tts(self, text):
        key = hashlib.md5(f"{self.voice}{self.rate}{text}".encode(), usedforsecurity=False).hexdigest()[:12]
        path = self.work / "tts" / f"{key}.mp3"
        if not path.exists():
            run([sys.executable, "-m", "edge_tts", "--voice", self.voice, f"--rate={self.rate}", "--text", text,
                 "--write-media", path])
        return path, duration(path)

    def frame_at(self, t):
        path = self.work / "frames" / f"f_{t:08.2f}.png"
        if not path.exists():
            run(["ffmpeg", "-v", "error", "-ss", t, "-i", self.src, "-frames:v", "1", "-y", path])
        return path


def font(kind, size):
    return ImageFont.truetype(FONTS[kind], size)


def text_w(f, s):
    return f.getbbox(s)[2]


# ---------------------------------------------------------------- drawing
def draw_pill(img, c, kicker, label):
    d = ImageDraw.Draw(img)
    fk, fl = font("bold", 22), font("semi", 36)
    w = max(text_w(fk, kicker), text_w(fl, label)) + 56
    d.rounded_rectangle((44, 36, 44 + w, 140), 18, fill=c["navy"] + (235,))
    d.rectangle((44, 36, 52, 140), fill=c["accent"] + (255,))
    d.text((72, 48), kicker, font=fk, fill=c["accent"] + (255,))
    d.text((72, 76), label, font=fl, fill=(255, 255, 255, 255))


def draw_typed(img, c, head, body):
    d = ImageDraw.Draw(img)
    fh, fb = font("bold", 22), font("mono", 28)
    lines = wrap(lambda s: text_w(fb, s), body, 820)
    x0, y0 = W - 44 - 900, 36
    d.rounded_rectangle((x0, y0, x0 + 900, y0 + 60 + 38 * len(lines)), 16, fill=(20, 26, 40, 238),
                        outline=c["accent"] + (255,), width=2)
    d.text((x0 + 28, y0 + 14), head.upper(), font=fh, fill=c["accent"] + (255,))
    for i, ln in enumerate(lines):
        d.text((x0 + 28, y0 + 46 + 38 * i), ln, font=fb, fill=(240, 240, 240, 255))


def draw_highlights(img, c, crop, boxes):
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    g, d, fl = ImageDraw.Draw(glow), ImageDraw.Draw(img), font("bold", 26)
    padded = [(x0 - 10, y0 - 8, x1 + 10, y1 + 8) for x0, y0, x1, y1 in (to_out(crop, b) for b in boxes)]
    for box in padded:
        g.rounded_rectangle(box, 12, outline=c["highlight"] + (160,), width=14)
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(8)))
    for box, b in zip(padded, boxes, strict=True):
        d.rounded_rectangle(box, 12, outline=c["highlight"] + (255,), width=5)
        label = b[4] if len(b) > 4 else None
        if label:
            x0, y0, x1, y1 = box
            tw = text_w(fl, label) + 28
            lx = min(x1 - tw, W - 40 - tw)
            ly = y0 - 44 if y0 > 200 else y1 + 6
            d.rounded_rectangle((lx, ly, lx + tw, ly + 40), 10, fill=c["highlight"] + (255,))
            d.text((lx + 14, ly + 4), label, font=fl, fill=c["ink"] + (255,))


def caption_png(text, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, f = ImageDraw.Draw(img), font("semi", 44)
    lines = wrap(lambda s: text_w(f, s), text, 1500)
    lh = 58
    bh, bw = lh * len(lines) + 34, max(text_w(f, ln) for ln in lines) + 64
    x0, y0 = (W - bw) // 2, H - 52 - bh
    d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), 16, fill=(8, 10, 18, 215))
    for i, ln in enumerate(lines):
        d.text(((W - text_w(f, ln)) // 2, y0 + 14 + lh * i), ln, font=f, fill=(255, 255, 255, 255))
    img.save(path)


def card_png(seg, c, path):
    img = Image.new("RGB", (W, H), c["ink"])
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c["ink"][i] * (1 - t) + c["navy"][i] * t * 0.9) for i in range(3)))
    d.rectangle((140, 300, 152, 720), fill=c["accent"])
    if seg.get("kicker"):
        d.text((190, 300), seg["kicker"].upper(), font=font("bold", 34), fill=c["accent"])
    if seg.get("title"):
        d.text((186, 356), seg["title"], font=font("bold", 120), fill=(255, 255, 255))
        if seg.get("subtitle"):
            d.text((190, 510), seg["subtitle"], font=font("reg", 50), fill=(225, 230, 240))
        if seg.get("note"):
            d.text((190, 620), seg["note"], font=font("reg", 34), fill=(170, 185, 210))
    lines = seg.get("lines", [])
    for i, s in enumerate(lines):
        last = i == len(lines) - 1 and len(lines) > 1
        d.text((190, 372 + 84 * i), s, font=font("semi", 58), fill=c["highlight"] if last else (255, 255, 255))
    img.save(path)


# ---------------------------------------------------------------- one segment
def render(ctx, sid, ver):
    spec, seg, c = ctx.spec, ctx.spec["segments"][sid], ctx.c
    audio = ctx.args.audio == "on"
    work = ctx.work / ctx.args.version / sid
    work.mkdir(parents=True, exist_ok=True)
    lines = seg["narration"]
    voiced = [ctx.tts(s) for s in lines] if audio else [(None, read_time(s)) for s in lines]
    spans, narr_len = lay_out_lines([d for _, d in voiced])
    cues = [(a, b, s, p) for (a, b), s, (p, _) in zip(spans, lines, voiced, strict=True)]

    hold = HOLD if seg.get("hold_highlights") else 0
    if seg["kind"] == "clip":
        speed, total = clip_timing(sum(b - a for a, b in seg["ranges"]), narr_len, hold)
    else:
        speed, total = 1.0, narr_len

    crop = resolve_crop(spec, seg["crop"]) if seg["kind"] != "card" else None
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if seg["kind"] != "card":
        bd = ImageDraw.Draw(base)
        for yy in range(180):   # dark band behind the step label
            bd.line([(0, yy), (W, yy)], fill=(0, 0, 0, int(200 * (1 - yy / 180) ** 1.5)))
    label = step_label(seg, ver.get("steps", []))
    if label:
        draw_pill(base, c, *label)
    if seg.get("typed"):
        draw_typed(base, c, "You type", seg["typed"])
    if seg.get("highlights"):
        draw_highlights(base, c, crop, seg["highlights"])
    if speed > 1.2 and not seg.get("typed"):
        dd, fb = ImageDraw.Draw(base), font("bold", 26)
        txt = f"{round(speed)}x speed"
        tw = text_w(fb, txt) + 30
        dd.rounded_rectangle((W - 44 - tw, 40, W - 44, 84), 12, fill=(20, 26, 40, 230))
        dd.text((W - 44 - tw + 15, 45), txt, font=fb, fill=c["accent"] + (255,))
    base.save(work / "base.png")
    overlays = [(work / "base.png", 0, total)]
    if seg.get("hold_highlights"):
        hi = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_highlights(hi, c, crop, seg["hold_highlights"])
        hi.save(work / "hold.png")
        overlays.append((work / "hold.png", max(0, total - HOLD - 0.7), total))

    caps = []
    for i, (a, b, s, _) in enumerate(cues):
        parts = split_caption(s)
        tot, ta = sum(len(p) for p in parts), a
        for j, part in enumerate(parts):
            tb = ta + (b - a) * len(part) / tot
            end = tb + (0.25 if j == len(parts) - 1 else 0)
            if ctx.args.captions == "on":
                f = work / f"cap_{i}_{j}.png"
                caption_png(part, f)
                overlays.append((f, ta, end))
            caps.append((ta, end, part))
            ta = tb

    inputs, fc = [], []
    if seg["kind"] == "card":
        card_png(seg, c, work / "card.png")
        inputs += ["-loop", "1", "-framerate", FPS, "-t", f"{total:.3f}", "-i", work / "card.png"]
        fc.append(f"[0:v]scale={W}:{H},fade=in:st=0:d=0.5,fade=out:st={total - 0.5:.3f}:d=0.5[v0]")
        nv = 1
    elif seg["kind"] == "still":
        cx, cy, cw, ch = crop
        inputs += ["-loop", "1", "-framerate", FPS, "-t", f"{total:.3f}", "-i", ctx.frame_at(seg["t"])]
        fc.append(f"[0:v]crop={cw}:{ch}:{cx}:{cy},scale={W}:{H}:flags=lanczos,setsar=1[v0]")
        nv = 1
    else:
        cx, cy, cw, ch = crop
        nv, pre = len(seg["ranges"]), []
        for k, (a, b) in enumerate(seg["ranges"]):
            inputs += ["-ss", a, "-to", b, "-i", ctx.src]
            chain = f"[{k}:v]fps={FPS},setpts=PTS-STARTPTS"
            for n, (bx0, by0, bx1, by1, ta, tb) in enumerate(seg.get("blur", [])):
                if ta < b and tb > a:
                    r = f"r{k}_{n}"
                    chain += (f"[{r}];[{r}]split[{r}a][{r}b];[{r}b]crop={bx1 - bx0}:{by1 - by0}:{bx0}:{by0},boxblur=10:2:6:2[{r}c];"
                              f"[{r}a][{r}c]overlay={bx0}:{by0}:enable='between(t,{max(0, ta - a):.2f},{tb - a:.2f})'")
            fc.append(chain + f"[s{k}]")
            pre.append(f"[s{k}]")
        fc.append("".join(pre) + f"concat=n={nv}:v=1:a=0[cat]")
        ycrop = cy
        if seg.get("pan"):
            y0, y1 = seg["pan"]
            length = sum(b - a for a, b in seg["ranges"])
            ycrop = f"'min({y1},{y0}+({y1}-{y0})*t/{length:.2f})'"
        fc.append(f"[cat]setpts=PTS/{speed},crop={cw}:{ch}:{cx}:{ycrop},scale={W}:{H}:flags=lanczos,setsar=1,"
                  f"tpad=stop_mode=clone:stop_duration={total:.3f},trim=0:{total:.3f},setpts=PTS-STARTPTS[v0]")

    cur, idx = "v0", nv
    for f, a, b in overlays:
        inputs += ["-loop", "1", "-framerate", FPS, "-t", f"{total:.3f}", "-i", f]
        fc.append(f"[{cur}][{idx}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[o{idx}]")
        cur, idx = f"o{idx}", idx + 1
    fc.append(f"[{cur}]format=yuv420p[vout]")
    maps = ["-map", "[vout]"]
    codec_a = []
    if audio:
        labels = []
        for a, _, _, p in cues:
            inputs += ["-i", p]
            ms = int(a * 1000)
            fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{idx}]")
            labels.append(f"[a{idx}]")
            idx += 1
        fc.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad,atrim=0:{total:.3f}[aout]")
        maps += ["-map", "[aout]"]
        codec_a = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    out = work.parent / f"{sid}.mp4"
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), *maps, "-r", FPS,
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", *codec_a, "-t", f"{total:.3f}", out])
    return out, total, caps, speed


# ---------------------------------------------------------------- main
def parse(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("spec", type=Path)
    p.add_argument("version")
    p.add_argument("--audio", choices=["on", "off"], default="on", help="spoken narration (off: silent, captions timed for reading)")
    p.add_argument("--captions", choices=["on", "off"], default="on", help="burned-in captions (the .srt is always written)")
    p.add_argument("--only", help="render one segment to check it")
    p.add_argument("--voice", default=DEFAULT_VOICE)
    p.add_argument("--rate", default=DEFAULT_RATE)
    return p.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    errs = validate(spec)
    if args.version not in spec.get("versions", {}):
        errs.append(f"no version {args.version!r}; have {list(spec.get('versions', {}))}")
    if args.audio == "off" and args.captions == "off":
        errs.append("--audio off with --captions off would leave no narration at all")
    if errs:
        sys.exit("spec problems:\n- " + "\n- ".join(errs))
    ctx = Ctx(args.spec.resolve(), spec, args)
    ver = spec["versions"][args.version]
    parts, srt, t0 = [], [], 0.0
    for sid in ver["segments"]:
        if args.only and sid != args.only:
            continue
        out, total, caps, speed = render(ctx, sid, ver)
        parts.append(out)
        srt += [(t0 + a, t0 + b, txt) for a, b, txt in caps]
        print(f"{sid:14s} start {t0:6.1f}s  len {total:5.1f}s  speed {speed}x", flush=True)
        t0 += duration(out)
    if args.only:
        print("WROTE", parts[0])
        return
    concat = ctx.work / args.version / "concat.txt"
    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    name = ver["output"] if args.audio == "on" else ver["output"].replace(".mp4", "_silent.mp4")
    final = ctx.out_dir / name
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", "-movflags", "+faststart", final])
    with open(final.with_suffix(".srt"), "w", encoding="utf-8") as fh:
        for i, (a, b, txt) in enumerate(srt, 1):
            fh.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n\n")
    print("WROTE", final, f"{duration(final):.1f}s")


if __name__ == "__main__":
    main()
