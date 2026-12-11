---
name: build-buddies
description: Run a team-style build flow in a repo: by day, agree a one-screen design page with the person you work for; overnight, build, prove it on the real app, review and fix to PR-ready without stopping; by morning, an HTML catch-up report. The person opens the PR. Only when the user types /build-buddies.
disable-model-invocation: true
---

# /build-buddies [repo] [issues]

A crew of agents that designs with you by day, builds overnight and reports in the morning. The steps, rules and models are in [FLOW.md](FLOW.md); which skill does what, and where each lives, is in [TOOLS.md](TOOLS.md); first-time setup is in [SETUP.md](SETUP.md). Read `FLOW.md` now if this session did not load it. If `personal.md` exists in this folder, read it too: it holds the user's own values (tracker, review rules, shared repos).

This skill sets the order and the two places the user is involved: the design page's go, and opening the PR.

Before starting, read `personal-lessons.md` in this folder and the repo's `.superpowers/LESSONS.md`, if they exist.

- `repo`: the folder to work in; default is the current folder.
- `issues`: specific issue IDs. If given, skip reading the tracker and use these as the set.

## The run
0. **Preflight.** Is `vendor/` here with its three folders (pstack, superpowers, pr-review-toolkit)? If not, stop and tell the user to restore it. Does the repo have a `verify-<app>` skill? If not, offer to build one with `create-verification-skill`.
1. **Day: intake and design page** (flow steps 1-2). Talk it through with the user until they write their one-sentence say-back. That sentence is the go. If the design came from an earlier session's design page, confirm it is still current and take their go on it.
2. **Night: steps 3-9 without stopping.** Start in a fresh session from the design page if this one is long. Keep the `show-me-your-work` decision log. Push the branch at the end; never open the PR.
3. **Morning: the report** (step 10). Final chat message: the report's first screen in under 150 words, and the link to the HTML, ending with "Learning runs when you tell me the PR is open, and again when it merges."
4. **When the user says the PR is open:** step 11, a short report and `reflect`, headed "Learn: at PR open". Watch it (step 12) only on their go.
5. **When it merges:** step 13, a short report, `reflect` and (if a mistake repeated) `correct`, headed "Learn: at PR merge".

**Don't stop for:** test failures, review findings, stale verify steps, choices between reasonable options, a subagent's bad output. Fix it, log it under "Choices I made without you", keep going.

**Do stop for:** the "Stop and ask" list in `FLOW.md`.

**Reviewers stay on** unless the user says "don't" for this run, whatever the token budget.
