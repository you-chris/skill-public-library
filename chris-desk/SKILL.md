---
name: chris-desk
description: "A daily research desk: a compact browsable page of 2-3 recent papers, ~3 tech news items and ~2 academy items, each with a takeaway, paragraph summary, at-a-glance strip, optional result chart and expandable details. Python fetches, scores against your projects, de-duplicates against what you have already seen, reads full text and renders; Claude does one short pick-and-write step. Trigger: /chris-desk, \"daily brief\", \"news brief\", \"run the desk\"."
allowed-tools: Bash, Read, Write, Grep, Glob, WebSearch
created: 2026-10-23
model: sonnet
---

# chris-desk

Code, config and `WRITING.md` live in this skill's folder (`<skill folder>`, for example `~/.claude/skills/chris-desk`; use its full literal path in commands). Code and config are in its `bin/`. Settings are in `bin/personal-config.json` (template: `bin/config.example.json`); `SETUP.md` explains them. In the steps below, `DATA` is the config's `dataDir` and `PAGES` is its `outputDir` (default `DATA/pages`). Generated files (`work/`, `out/`, `.cache/`) live in `DATA`, outside git. Papers are fetched through the shared `research-sources` skill. If `personal.md` exists in this skill's folder, read it first.

Unattended runs: proceed through every step without asking, including the commit and push when step 7 applies.

## Steps

1. `cd "<skill folder>/bin"` and set `TODAY=$(date +%Y-%m-%d)`.
2. Free fetch, score, de-duplicate and full-text step (about 1 to 2 minutes, no model tokens):
   ```bash
   PYTHONIOENCODING=utf8 python -X utf8 prepare.py --date $TODAY
   ```
3. Read `<skill folder>/WRITING.md` in full, then `DATA/work/$TODAY/brief_input.json`. Do not read anything else.
4. If `pipeline.degraded` is true, run step 2 once more. If it is still degraded, stop and report that in one line. Never write from a degraded run.
4b. Thin-pool fallback (bounded cost): if fewer than 3 tech candidates clear the news bar in `WRITING.md`, or fewer than 2 academy candidates are real institutional news, run at most 3 `WebSearch` calls in total (mode "standard"), for example `agentic AI news this week`, `NIH funding policy AI this week`, `journal AI policy peer review this week`. Use only results from the run week, from serious outlets, and apply the same bar. Cite the real URL. Never write from a search snippet alone. Say in the report that the fallback ran.
5. Pick and write per `WRITING.md`, and save `DATA/work/$TODAY/content.json`. A quiet day is fine: write fewer items. Never pad with old or weak items.
6. Build:
   ```bash
   PYTHONIOENCODING=utf8 python -X utf8 build.py --date $TODAY
   ```
   Fix every `ERROR` in `content.json` and run it again. Warnings are advisory. Do not open the page in a browser.
7. Only if `PAGES` is inside a git repository and the user wants the pages committed (for example when `personal.md` says so): commit only the desk output, not other pending changes in that repo.
   ```bash
   cd "<repo root>"
   git add "<PAGES relative to the repo root>"
   git commit -m "Desk $TODAY"
   git push
   ```
   If the push fails, do not force-push or rebase. Leave the commit local and say so.
8. Report in a few lines: the page path as a `file:///` link with `%20` for spaces, items shown per section, sources failed, `paper_sources_down`, `already_seen_dropped`, and whether the push worked (if step 7 ran).

## Rules that matter
- Style, schema, charts, honesty and the recency and already-seen rules are in `WRITING.md`. It is the single source of truth. Edit it there.
- Steer picks by editing `personal-profile.json`, `personal-queries.json` or `personal-sources.json` in `bin/` (copy the shipped `profile.json`, `queries.json`, `sources.json` to start). The desk uses a `personal-` file when it exists. Code changes go through a chris-skills PR.
- Use Sonnet. Do not switch to a larger model.
