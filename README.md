# skill-public-library

Skills for [Claude Code](https://claude.com/claude-code) that I use for research and writing work, shared so you can pick the ones you want. MIT licensed.

## Use a skill

Claude Code loads a skill from `~/.claude/skills/<name>/SKILL.md`, so a skill is just a folder you copy there. The folders here are grouped (`research/`, `slides/`, ...) only so they are easy to browse; copy the skill's own folder, not the group.

```bash
git clone https://github.com/you-chris/skill-public-library.git
cp -r skill-public-library/<group>/<name> ~/.claude/skills/
```

On Windows PowerShell: `Copy-Item -Recurse skill-public-library\<group>\<name> $HOME\.claude\skills\`.

Then read the skill's `SETUP.md` if it has one (a few steps: install a Python package, copy `config.example.json` to `personal-config.json`, fill in your own details). Each skill works from neutral defaults; a `personal.md` or `personal-config.json` in the skill's folder, which you create, holds your own values and stays on your machine. Skills marked in **Needs** use another skill from this list, or a Claude Code plugin (`plugin:<name>`), so install those too.

Start a new Claude Code session after copying, then run the skill by name (for example `/research-sources`) or ask for what it does.

## Skills

<!-- catalogue:start -->
### Research

Find, read and keep up with papers.

| Skill | What it does | Needs |
|---|---|---|
| [`daily-desk`](research/daily-desk) | A daily research desk: a compact browsable page of 2-3 recent papers, ~3 tech news items and ~2 academy items… | research-sources |
| [`research-sources`](research/research-sources) | The catalog and search tool for academic research (papers, citations, trials, grants, open-access full text). | - |
| [`zotlit-analysis`](research/zotlit-analysis) | Analyze an academic paper for a ZotLit literature note: ranked fast or deep analysis tied to the user's proje… | research-sources |

### Slides

Build and revise PowerPoint decks.

| Skill | What it does | Needs |
|---|---|---|
| [`ppt-partner`](slides/ppt-partner) | Build or revise PowerPoint decks and one-page figures with Chris You's slide kit, in your own template and br… | - |

### Meeting notes

Turn a meeting recording or your raw notes into clean notes.

| Skill | What it does | Needs |
|---|---|---|
| [`meeting-note-cleanup`](meeting-notes/meeting-note-cleanup) | Rewrite a raw, stream-of-consciousness meeting/seminar note into a clean, organized version in place — restru… | - |
| [`transcript-note`](meeting-notes/transcript-note) | Use when the user has a conversation/meeting transcript already in hand — pasted into chat, or a file (.vtt/.… | - |

### Standalone tools

Small tools that need nothing else.

| Skill | What it does | Needs |
|---|---|---|
| [`arch-diagram`](tools/arch-diagram) | Draw an architecture diagram (the parts of a system as icon nodes in tagged containers, with numbered arrows… | - |
| [`customer-rep`](tools/customer-rep) | Talk to a company's customer service chat on the user's behalf, in a browser (Claude in Chrome or the desktop… | - |
| [`excalidraw-diagram`](tools/excalidraw-diagram) | Generate, extend or redraw a flowchart/process diagram as a native, editable Excalidraw drawing inside an Obs… | - |
| [`video-voodoo`](tools/video-voodoo) | Turn one raw screen recording (OBS, Win+Alt+R) into a polished demo video - zoomed shots, step labels, "You t… | plugin:stop-slop (optional) |

### Academic profile

Keep CV, website and posts in step.

| Skill | What it does | Needs |
|---|---|---|
| [`academic-update`](academic-profile/academic-update) | One command to bring the user's CV, resume, and website up to date together: runs cv-update (refs.bib, other… | cv-update, site-sync |
| [`cv-update`](academic-profile/cv-update) | Update the user's LaTeX CV and resume: add or update publications in refs.bib (from a description, DOI, PDF,… | research-sources |
| [`linkedin-post`](academic-profile/linkedin-post) | Draft a LinkedIn post announcing something the user just added to their website: a talk, a new paper, a news… | site-sync, plugin:stop-slop |
| [`site-sync`](academic-profile/site-sync) | Sync and update the user's personal academic website (a static site in its own git repo, served by GitHub Pag… | - |

### Agentic coding

Build a change end to end with agents: design page, build, review, proof and the pull request.

| Skill | What it does | Needs |
|---|---|---|
| [`build-buddies`](coding/build-buddies) | Run a team-style build flow in a repo: by day, agree a one-screen design page with the person you work for; o… | pr-writeup |
| [`pr-writeup`](coding/pr-writeup) | Write a pull request description in a short fixed shape (Before/After table, changes, verification, what was… | - |

### Apps

Programs that run on their own (not skills; copy the folder, follow its README).

| App | What it does |
|---|---|
| [`apps/meeting-recorder`](apps/meeting-recorder) | Local meeting recorder for Windows: your mic and system audio as two tracks, Whisper transcript, speaker split, live transcript and a Claude companion. |
<!-- catalogue:end -->

## Recording people

Some skills work with meeting recordings or transcripts. Make sure everyone in a conversation knows about and agrees to a recording before you make one. Laws differ by place, and workplaces, schools and clinics often add their own rules.

## About this repo

The skills here are copied automatically from my private skills folder, which also holds skills tied to my own work. Skills in `shared/` and personal settings never come across. Issues and pull requests are welcome, but changes land in the private source first, so a fix may take a sync to appear.

## License

[MIT](LICENSE). Some skills bundle their own license notes (for example `ppt-partner/LICENSES.md`).
