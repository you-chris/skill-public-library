---
name: video-voodoo
description: Turn one raw screen recording (OBS, Win+Alt+R) into a polished demo video - zoomed shots, step labels, "You type" prompt cards, amber highlight boxes, blurred private details, title and end cards, burned-in captions and an .srt - with optional spoken narration (edge-tts, Ava at +10% by default; --audio off makes a silent captioned cut). One take can yield several cuts (a full walkthrough and a short version). Cuts anything off-demo (other apps, file pickers, notifications, private paths) and reports every cut. Never sends or uploads the video. Trigger: /video-voodoo, "video voodoo", "edit this recording", "make a demo video", "narrate this screen recording", "turn this into a polished demo", "cut a short version".
---

# video-voodoo

Python, ffmpeg and Pillow do the work; Claude watches the footage, writes the spec and the narration, and checks the renders. If `personal.md` exists in this skill's folder, read it first: it holds the owner's own paths and notes.

## Commands

`<skill folder>` is the folder this `SKILL.md` is in (for example `~/.claude/skills/video-voodoo`). Use the full literal path, not `~` or `$HOME`, and run each command as its own Bash call.

```
python "<skill folder>/bin/frames.py" info <video>
python "<skill folder>/bin/frames.py" sheets <video> <out_dir> [--every 2]
python "<skill folder>/bin/frames.py" grab <video> <out_dir> <t> [<t> ...] [--crop x,y,w,h]
python "<skill folder>/bin/frames.py" changes <video> --region x,y,w,h [--threshold 12]
python "<skill folder>/bin/build.py" <spec.json> <version> [--audio on|off] [--captions on|off] [--only <segment>] [--voice <edge voice>] [--rate +10%]
```

- `--audio on` (default): edge-tts speaks each narration line; clips speed up to fit the voice.
- `--audio off`: no audio track; captions are timed for reading (15 characters a second, at least 1.8 s), and the file gets `_silent` in its name. Can't be combined with `--captions off`.
- `--captions off`: no burned-in captions (the .srt is still written), for when the player shows the .srt.
- Needs ffmpeg on PATH and `pip install -r requirements.txt` (Pillow, numpy, edge-tts). Fonts are Segoe UI and Consolas from `C:/Windows/Fonts`.

## Steps

1. **Get the recording and the goal.** Who watches it, which cuts (full, short), audio or silent. Default: audio on, Ava +10%.
2. **Make a working folder outside any notes vault or repo**, next to the recording's project (e.g. `Documents\<Project> Demo\Video Edit\`). The spec, renders and TTS cache live there; finished MP4s go to its parent.
3. **Watch it.** `frames.py info`, then `sheets` (every 2 s) and Read every sheet. Note each step's time range, what's on screen, and every moment that is off-demo: other windows (chat apps, Claude, OBS, file pickers showing folders), taskbar previews, notifications, private paths or names in command lines, sidebars listing other chats or projects. `changes` on an area that should stay plain (the app's empty title bar) catches covering windows shorter than the sheet interval.
4. **Measure.** `grab` full-size frames at the moments you'll show; pick 16:9 crops that keep the action and drop the sidebar, file tree and taskbar; measure highlight boxes on those frames.
5. **Write the spec** (format below). Cut off-demo moments by leaving them out of `ranges`; blur private lines that sit inside a kept shot. Write narration in plain full sentences: no two- or three-word fragments, no "X. Y. Z." rhythm, no tricolons for effect. Say what's on screen, in the order it appears. If the stop-slop skill is available, run it on the narration.
6. **Test two segments** with `--only` (one still with highlights, one sped-up clip), grab a frame from each, and look: is the zoom readable, do the boxes land on the rows, is anything private visible?
7. **Render each version**, then grab frames every ~15 s of the final and look at every one. Fix and rerender (TTS is cached, so reruns take about a minute).
8. **Report:** the files, each version's length, what each covers, every cut and blur with its source time, and anything private still on screen that you chose to keep. Don't send the video to anyone; the user reviews it first.

## Spec format

JSON; relative paths resolve from the spec file. `examples/demo-walkthrough.json` is a complete one (a `personal-examples/` folder, when present, holds the owner's own real spec).

```json
{
 "source": "take.mp4",
 "output_dir": "..",
 "work_dir": "work",
 "theme": {"navy": [0,45,114], "accent": [104,172,229], "highlight": [255,200,69], "ink": [12,16,28]},
 "crops": {"chat": [620, 388, 1160, 652]},
 "segments": {
  "title": {"kind": "card", "kicker": "Live demo", "title": "Tool Name", "subtitle": "One line", "note": "Full walkthrough", "narration": ["..."]},
  "run":   {"kind": "clip", "ranges": [[99.8, 120.6]], "crop": "chat", "step": "Run it", "typed": "the prompt", "blur": [[x0,y0,x1,y1,t0,t1]], "narration": ["..."]},
  "res":   {"kind": "still", "t": 128.0, "crop": [620,250,1160,652], "step": "Read the results", "highlights": [[x0,y0,x1,y1,"label or null"]], "narration": ["..."]},
  "turn2": {"kind": "clip", "ranges": [[156.6, 165.8]], "crop": "chat", "step": "Push back", "follow": 1, "hold_highlights": [[x0,y0,x1,y1,null]], "narration": ["..."]},
  "end":   {"kind": "card", "kicker": "Takeaway", "lines": ["...", "last line is highlighted"], "narration": ["..."]}
 },
 "versions": {
  "full":  {"output": "Demo_Full.mp4",  "steps": ["Run it", "Read the results"], "segments": ["title", "run", "res", "turn2", "end"]},
  "short": {"output": "Demo_Short.mp4", "steps": ["Run it", "Read the results"], "segments": ["title", "run", "res", "end"]}
 }
}
```

- All coordinates are source pixels (1920x1080 recording). Crops are `[x, y, w, h]` and must be 16:9; output is 1920x1080, 30 fps.
- `step` shows "STEP n OF m" from the version's `steps`; with `follow: n` it shows "FOLLOW-UP n" instead.
- `typed` shows a "You type" card top right. `highlights` sit on the whole segment; `hold_highlights` appear when a clip freezes on its last frame (3.5 s).
- `pan: [y0, y1]` scrolls a clip's crop down over its length. `blur` boxes apply between source times t0 and t1.
- A clip never plays slower than real time and speeds up to 8x at most; a speed badge shows above 1.2x.

## Rules

- Off-demo material never makes the cut: other apps, Claude windows, file pickers, notifications, OBS. List every cut and blur in the report.
- Never upload, send or share the video; hand the user the file links.
- Narration describes what the footage shows. If the run differs from a reference (an answer key, a script), narrate what happened and tell the user about the difference.
