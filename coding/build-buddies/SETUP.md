# Setting up build-buddies

build-buddies is a flow plus the skills it calls, all in this folder. There is nothing to install. These steps make it yours.

## 1. Copy the skill
Copy the whole `build-buddies` folder to `~/.claude/skills/`. Keep `vendor/` with it: it holds the three open-source projects the flow uses (see `TOOLS.md`). Also copy the `pr-writeup` skill folder to `~/.claude/skills/` (step 10 uses it for the PR description, screenshots and GIF), and run `bun install` once inside it (needs [Bun](https://bun.sh), and Chrome or Edge for the GIF).

## 2. Put your own values in `personal.md`
Create `personal.md` in this folder. It stays on your machine and is never published. Useful things to put in it:
- **Your tracker:** where issues live and how to list yours (for example `gh issue list --assignee @me`).
- **Where design pages go,** and whether you want them as HTML.
- **Shared repos:** which repos belong to a team, so design pages, reports and the decision log stay local there.
- **Outside dependencies to probe first** when proving a change (a VPN, a model endpoint, a database).
- **Stop-and-ask additions:** anything beyond the list in `FLOW.md` (for example privacy rules for a data set).
- **A second reviewer,** if you have one (see below).

## 3. (Optional) Per-role models
Create `~/.claude/rules/pstack-models.md`, one line per role, for example:

```
feature, bug-fix: sonnet session
judgment and prose: opus high
how explorer: haiku medium
arena runners: sonnet session, sonnet session, sonnet session
arena cross-judge pool: opus high
swarm workers: sonnet session
reflect judgment, divergent, synthesizer: opus high
interrogate reviewers: sonnet high
```

`session` means that worker runs at the same reasoning effort as the session that dispatches it (capped at `high`); a fixed level stays fixed, so judges and reviewers stay `high`. A role you leave out falls back to the skill's default.

## 4. (Optional) A second reviewer
`bin/codex_ask.py` asks the Codex CLI for a second opinion and records the usage in `personal-codex-usage.tsv`. It needs the Codex CLI installed and signed in. Without it, skip the second-reviewer steps or use another Claude reviewer.

## 5. Keep the copies current
```bash
python bin/plugin_watch.py            # report for pstack, superpowers and pr-review-toolkit
python bin/plugin_watch.py --quiet    # only what has something notable
```
It reads GitHub and prints new features and fixes since the copied versions; it changes nothing. To take an update, copy the new version into `vendor/<name>/` and update its `VENDOR.md` and `vendor/vendor.json`. Set `GITHUB_TOKEN` if you hit a rate limit.

## 6. Try it
In a repo with a small issue, type `/build-buddies`. First time, pick a repo that has (or can get) a `verify-<app>` skill; the skill offers to build one.
