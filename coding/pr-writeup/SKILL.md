---
name: pr-writeup
description: Write a pull request description in a short fixed shape (Before/After table, changes, verification, what was not verified), add a walkthrough GIF and screenshots when the UI changes, and make and upload them with the scripts in this folder. Use when asked to open or write a PR, to write a PR description, or when build-buddies reaches its report step. A repo's own PR skill or template wins on repo rules (branch names, labels, tracker links); this skill supplies the body shape and the tools.
---

# PR write-up

Derived from a team repo's PR skill and screenshot script, with the repo-specific parts taken out (tracker flow, labels, sign-in). Your own repo's notes and sign-in helper belong in `personal.md` and `personal-examples/`, which are never shared.

Keep bodies short. Lead with the point, use `file:line` anchors instead of pasted code where a pointer will do, and cut any section you have nothing real to put in. If the table or a screenshot already shows it, don't also write it out.

## Which rules apply
1. The repo's own PR skill, `PULL_REQUEST_TEMPLATE` or `CONTRIBUTING` wins on repo rules: branch names, title format, labels, issue and tracker links, required sections. If a template has its own headings, keep them and put the content below in them.
2. Everything else follows this skill. Defaults when the repo says nothing: branch `<issue#>-<slug>` from an issue, otherwise `fix/<slug>` or `feat/<slug>`; title `<type>: <lowercase summary>` with type `fix`, `feat`, `perf`, `refactor`, `test` or `docs` (`wip:` if not ready to merge); never commit `.env`, keys or build output.

## Before writing
Run the repo's checks first (typecheck, tests, lint on the changed files only). Verification reports only what you ran and saw pass.

## The body (every PR)

```markdown
Closes #N

One or two sentences: what changed and why it was needed.

## Summary of changes

| | Before | After |
|---|---|---|
| Thing that changed | How it was, a few words | How it is now, a few words |

## Changes

- Change, anchored to `path/file.ts:42`

## Verification

typecheck clean · N tests pass · lint clean on changed files

<attribution line, if you have one>
```

Every PR has the Summary of changes table, UI or not: one row per change, a few words per cell, small changes included. Drop `Closes` if there is no issue.

Add these only when they apply:
- `## Watch out`, after the changes: schema migrations, persisted data, altered defaults, anything a reviewer should check closely.
- `## Before merge`: production steps in the order to run them (read-only checks, then migrations), then what to set in a portal after merge.
- `## Not verified`: what you did not confirm, stated plainly (no app, no database, a blocked live check), so no claim implies more than you checked.

## The body when the UI changes
In this order:
1. **Summary** and the Before / After table, which carries every change.
2. **`## Demo`**: one line saying what the GIF shows, then the GIF of the flow.
3. **`## Screenshots`**: five at most, for the changes a reviewer most needs to see (a new screen, a new flow). A small fix (a label, a moved button) gets a table row, not a screenshot. Numbered, one-line caption each.
4. **Not shown in screenshots**: one `<details>` dropdown for everything else (backend, migrations, scripts, small fixes), a line each with a file anchor.
5. **Bottom**: Watch out, Before merge, Verification, Not verified. Essentials only.

## Draft check (before calling it ready)
Compare the draft with this list one item at a time:
- The Before / After table is there, one row per change.
- Every change in `## Changes` has a file anchor.
- Verification names only what ran and passed; everything blocked is under Not verified.
- UI change: Demo and Screenshots are there, or the draft says a GIF is owed and why (for example no running app).
- No real names, emails, or student or patient data in text or images.
- The repo's own template headings and rules are followed, if it has them.

## Screenshots and GIF

One-time setup: `bun install` in this skill folder (it needs `gifenc` and `pngjs`). Chrome or Edge must be installed (set `CHROME` to its path if it is not found). The app you are showing must already be running.

Run from inside the repo being shown, so `--upload` finds its GitHub remote:

```
bun <skill folder>/scripts/shots.ts <steps file> --out <dir>
```

It shoots at twice the screen's resolution (shots from a scaled-down window come out blurry on GitHub), marks each click, boxes whatever a step names, adds a caption bar, and saves `shots/NN-name.png` and `walkthrough.gif`. Keep the steps file out of the repo. `examples/steps.example.ts` is a working one.

Steps file fields:
- Top level: `base` (default `http://localhost:3000`, or `SHOTS_BASE`), `start` (first path), `steps`, `width` and `height` (default 1440 x 900), `gifWidth`, `barColor`, `mask` (text swapped before every shot, for example a real name), `hide` (CSS selectors hidden on every page), `prepare` (JavaScript run after every page load), `cookies`, and `as` plus `signIn` when the page needs a sign-in (below).
- Each step: `go` (navigate), `do` (`click`, `type`, `press`, `hover`, `scroll`, `wait`, `upload`), `on` (what to act on), `text`, `at: "end"` or `clear: true` for `type`, `key` for `press` (for example `Control+z`), `file` for `upload` (`on` is the file input's selector), `show` (things to box), `caption`, `shot` (save a screenshot with this name), `crop` (clip the shot to an element), `ms` (wait after the step), `hold` (how long the frame stays in the GIF), `gif: false` (leave the step out of the GIF), and `api: "GET /path"` with `body` and `save` (seed or look up data through the app's own API; a saved value is used later as `${name.path}`).
- `on`, `show` and `crop` take visible text, a CSS selector, or `{ text, near, nth }` when the text appears more than once.
- The script stops with an error if something it should show is not on the page. Seed the data; do not skip the step.
- `signIn(who, { base })` returns the cookies that sign `who` in. Use local test people only, never a real account.

Privacy: crop to the change, shoot as test people, and mask any real name that still shows.

Upload: open the PR first, then `bun <skill folder>/scripts/shots.ts <steps file> --out <dir> --upload <PR#>` (or `bun .../shots.ts <out dir> --upload <PR#>` for an earlier run). It puts the images on GitHub through the PR's comment box, posts nothing, and writes `images.md` with an `<img>` tag for each. Paste those into the body and run `gh pr edit`. The first run opens a Chrome window to sign in to GitHub once (its own profile, `~/.pr-shots/github`).

If the app cannot be started, do not skip silently: write "GIF owed: <why>" in the draft and the report.

## Opening the PR
Write the body to a file; do not inline it (`--body` mangles multi-line markdown):

```
gh pr create --base main --title "fix: ..." --body-file <file> [--label ...]
gh pr edit <N> --body-file <file>
```

Opening a PR is outward-facing. Open it only when asked; inside build-buddies the manager opens it, so hand over the body file and the command. Report the URL `gh` prints.
