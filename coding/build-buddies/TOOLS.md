# Tools the flow uses

The flow in [FLOW.md](FLOW.md) is made of other people's skills, plus a few small rules of its own. All three sources are open source and kept in this folder, so the flow works with nothing else installed.

| Source | Licence | Where it is here | What the flow takes from it |
|---|---|---|---|
| **pstack** (Lauren Tan) | MIT | `vendor/pstack/` | Understanding, code-shape design, proof, the catch-up, learning, and six principle skills (27 skills, listed below) |
| **superpowers** (Jesse Vincent) | MIT | `vendor/superpowers/` | `brainstorming`, `writing-plans`, `subagent-driven-development`, `using-git-worktrees`, `test-driven-development`, `requesting-code-review` (the final whole-branch review), `receiving-code-review`, `systematic-debugging` (8 skills) |
| **pr-review-toolkit** (Anthropic) | Apache 2.0 | `vendor/pr-review-toolkit/` | Six specialist reviewer agents (not skills): `pr-test-analyzer`, `silent-failure-hunter`, `type-design-analyzer`, `comment-analyzer`, `code-simplifier`, `code-reviewer` |

`VENDOR.md` in each folder records the source repository, the version, the date it was copied and what was trimmed. If you already have one of these installed as a plugin, you can read its skills from the plugin folder instead; the contents are the same, plus the parts trimmed here.

## pstack skills the flow calls

| Step | Skills |
|---|---|
| Understand (1-2) | `teach` (runs `how` and `why`), `in-your-own-words`, `sharpen`, `recall` |
| Code shape (3) | `architect`, `arena`, `figure-it-out` (large migrations) |
| Night run (3-9) | `show-me-your-work` (the decision log, every run) |
| Build (5) | `ketchup` (status after each merge) |
| Prove (6) | `create-verification-skill`, `maintain-verification-skill` (and the `verify-<app>` skill they build) |
| Review (7) | `interrogate`, `blast-radius`, `create-formal-verification-skill`, `maintain-formal-verification-skill`, `swarm` |
| Report (10) | `ketchup`, `bro` |
| Learn (11, 13: at PR open and at PR merge) | `reflect`, `correct` |

**Principles** (`principle-*`). Six are kept, each tied to a step: `prove-it-works` before saying "done" (6, 8), `fix-root-causes` for any bug (8), `subtract-before-you-add` and `laziness-protocol` on refactors (5), `test-behavior-not-implementation` for tests (5), `never-block-on-the-human` (matches "stop and ask" in FLOW.md).

## Other parts of the flow
- **Running the reviewer agents (step 7):** they are plain markdown files in `vendor/pr-review-toolkit/agents/`. With the plugin off, dispatch a general-purpose agent (with `model` set) and tell it to read that file first and follow it as its instructions. With the plugin on you can use the agent type by name; the result is the same.
- **Talk or automate (step 1):** superpowers `brainstorming` when something that matters is missing or the manager wants to talk; otherwise the agents draft the design page themselves. Not a replacement for `architect` and `arena`, which design the code's shape.
- **PR description and GIF (step 10):** the library's `pr-writeup` skill (its own folder, `~/.claude/skills/pr-writeup`): the body shape, a draft check, and the scripts that make and upload the screenshots and GIF. The repo's own PR skill or template, if it has one (for example a `pr-issue` skill), adds the repo's rules on top.

## Removed from the copies (2026-12-10)
Kept: parts used in more than one session of real work, plus what the flow depends on. Removed, with a one-line reason; the full lists are in each folder's `VENDOR.md`.
- **pstack, 13 skills and 18 principles:** `statechart` (checks a hand-written TLA+ model of a flow and draws it; needs a model written first and Java, and is rarely the right check), `poteto-mode`, `poteto-help` (one person's working style), `setup-pstack` (set per-role models by hand instead; see below), `make-bot-ui` (tied to the author's own bot setup), `automate-me`, `no-comments`, `ketchup-video`, `tdd` (superpowers' `test-driven-development` is the one), `unslop` (use a writing-style skill of your own), `technical-writing`, `benchmark-checklist`, `typescript-best-practices`, and the 18 principle skills that were never used.
- **superpowers, 7 skills:** `finishing-a-development-branch` (offers merge or PR; the flow pushes the branch and never opens the PR), `verification-before-completion` (folded into step 8 as one rule), `dispatching-parallel-agents` (steps 5 and 7 already run agents in parallel), `executing-plans` (engineers are always subagents), `using-superpowers`, `diagnosing-superpowers`, `writing-skills`.
- **pr-review-toolkit:** the `/review-pr` command (step 7 does its own review fan-out). All six agents stay.
- Kept skills still mention a few removed ones, mostly `poteto-mode`, `unslop`, `finishing-a-development-branch` and `executing-plans`. Skip those mentions. When updating from upstream, copy only the kept skills.

## Using pstack in Claude Code
- pstack skills are user-invoked only, so the Skill tool refuses them. Read the skill's `SKILL.md` from `vendor/pstack/skills/<name>/` and follow it, after reading `vendor/pstack/docs/harness/claude-code.md` (the adapter) once per session. You can also type `/pstack:<name>` if the plugin is installed.
- Where a pstack skill picks another vendor's model (a cross-judge or attacker), use an Opus judge or a Claude attacker. If you have a second reviewer set up, use it where a second opinion helps.
- This flow is the router. Do not run pstack's playbooks (autopilot, orchestrate) wholesale: you open every PR, and those playbooks land them.
- Per-role models go in `~/.claude/rules/pstack-models.md`, one line per role (feature work, bug fixes, how and why, arena runners, swarm workers, reviewers). A role you do not list falls back to the skill's default.

## A second reviewer (optional)
The flow can ask a second model for a second opinion when the main judge hesitates or the decision is critical. `bin/codex_ask.py` does this with the Codex CLI: it sends a brief, saves the answer and records the usage. It is optional; without it, use another Claude reviewer or skip the step. The main judge always decides.

## Keeping the copies current
`bin/plugin_watch.py` lists new, notable changes in the three upstream projects since the copied versions (new features and fixes; chores and docs are skipped). It only reads. When it reports something worth having, copy the new version over `vendor/<name>/` and update its `VENDOR.md`. See [SETUP.md](SETUP.md).
