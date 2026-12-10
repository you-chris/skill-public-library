# ppt-partner

A skill for Claude Code and Codex that builds PowerPoint decks and one-page figures with you, in rounds: it plans each slide with you first, builds it in your own template, looks at every slide as an image and fixes what's off, keeps the edits you make by hand, and learns your corrections so the next deck takes fewer rounds.

Chris You built it for his own decks and shares it here. His example decks come along as a layout library: ways to lay out a slide, icons, and above all ways to *draw out* an idea instead of writing it. Your decks use your template, your name and your style, never his.

## Install (about 5 minutes)

**1. Python packages.** You need Python 3.10 or newer, then, inside this folder:

```
pip install -r requirements.txt
```

(on a Mac, use `pip3`). You also need PowerPoint, on Windows or Mac, so the kit can look at its slides.

**2. Copy this folder to where your agent looks for skills,** and name the copy `ppt-partner`:

| Agent | Put this folder at |
|---|---|
| Claude Code (terminal, desktop app, VS Code) | `~/.claude/skills/ppt-partner/` (Windows: `C:\Users\<you>\.claude\skills\ppt-partner\`) |
| Codex (CLI or app) | `~/.agents/skills/ppt-partner/` (Windows: `C:\Users\<you>\.agents\skills\ppt-partner\`). Older Codex versions read `~/.codex/skills/` instead. |

The folder should contain `SKILL.md` directly (not inside another folder). Start a new session afterwards so the agent picks it up.

**3. Set it up.** In a new session, say **"set up ppt-partner"**. You pick one of two modes:
- **Quick** (about 2 minutes): Chris's defaults for everything, plus three questions: your template, your best slides, and an optional footer (your name or logo).
- **Full walkthrough** (about 5 minutes): every choice, with preview images.

Have these ready if you have them: your PowerPoint template (.potx or .pptx), a few decks or slides you like, and a logo or name image if you want one on every slide. None are required: with no template, decks use Chris's plain navy-and-mint look with no logos.

## Using it
Use Claude Code or Codex (the kit needs to run scripts on your computer; the regular Claude chat app can't do that well). Say "help me with a deck" and give it an outline, notes, or an old deck. To rework an old one, say "revise my <deck>" and point to it. It shows you the plan for each slide in a few lines first and builds after you agree. If you ever want gray-box sketches instead, ask for a "wireframe" (it costs more tokens). Edit the .pptx yourself whenever you like; the next round keeps your changes. It learns as it goes: when you correct the look or wording, or edit a deck by hand, it updates your `style.md` on its own and tells you in one line what it noted.

Add to your library any time: drop templates into your workspace's `templates/`, your best slides into `my-examples/`, and older decks into `past-decks/`.

To change your answers later: "change my ppt-partner settings". To check your setup: `python tools/doctor.py`.

## Saving tokens
Looking at slide images is the expensive part. The kit pitches in words by default, looks at a whole deck on one contact sheet, re-renders only the slides that changed, and skips the setup style check unless you ask. A smaller model is fine for quick edits.

## Your style
**Nothing here is a hard rule.** Your settings and `style.md` are starting points. In any deck you can just ask for something else (a different template, more or less text, a layout from scratch) and the kit does it for that deck.

Your decks, templates, settings and `style.md` live in your own workspace folder (chosen at setup), never in this kit. `style.md` is plain text: edit it any time. It starts from one of three presets (Minimal text, Balanced, Text-heavy), and the kit rewrites it in place as it learns your taste, keeping it short.

## Updating
Replace this folder with the new version. Your workspace isn't touched. `CHANGELOG.md` says what changed.

## What's here
- `SKILL.md`: the entry point both agents load. `KIT.md`: all the rules.
- `setup/`: the setup interview (quick or full), style presets, the slide pattern library (`patterns.md`).
- `tools/`: slide helpers, wireframes, slide copier, edit protection and lint, renderer, contact sheet, doctor.
- `examples/`: Chris's finished decks and figures, logos removed, for layouts and drawing ideas. `icons/`: Lucide plus a few logos of common tools.
- `templates/`: empty; your templates live in your workspace.
- `extras/animation/`: optional motion helpers, used only when you ask.

Questions or problems: open an issue on the repository.
