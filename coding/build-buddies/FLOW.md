# The build flow: day, night, morning

A crew of agents builds software the way a small team would. You are the manager, not the developer: the main session is the owner and project manager, and subagents are engineers, verifiers and reviewers. You approve one design page and open the pull request yourself. Everything between runs on its own.

Which skill does what, and where each lives, is in [TOOLS.md](TOOLS.md). Your own values (tracker, review rules, shared repos, anything private) are in `personal.md` if you made one; see [SETUP.md](SETUP.md).

## When this applies
Building or changing a feature, fixing a non-trivial bug, or anything that ends in a branch or PR. Not for quick scripts, one-off analysis, reading code or answering questions: just do those.

## Cost
Every subagent pays roughly 110-130k tokens to load context, so use as few as the work needs: fewer, broader agents, and follow-ups to a still-useful agent go by `SendMessage`. The ceilings below are not targets. Review is not where to save: reviewers stay on unless the manager says "don't" for that run.

## How the parts are called
The skills this flow names live in `vendor/`. They are not installed as plugins, so the Skill tool cannot load them (pstack's are user-invoked only). A skill is used only when its file is read and followed: the owner reads `vendor/<pstack|superpowers>/skills/<name>/SKILL.md` before the step that names it, and the reviewer agents are `vendor/pr-review-toolkit/agents/<name>.md`. When a subagent should follow one (the explainer, an engineer, a reviewer), its brief gives that path and says to read it first. Naming a skill in a brief without the path does not use it. A step may skip a part when it does not apply, but the report says so under **Parts used**.

## Day: understand and agree (with the manager)
1. **Intake.** Read the issues from the repo's tracker (cheap readers, for example Haiku). Group related issues into one PR (about a day's work, under about 3,000 changed lines, nothing blocked). Check teammates first: open PRs, recent merges on main, and chat or tracker activity on the area touched. Give a rough usage estimate. Restate the goal in your own words (`in-your-own-words`); use `sharpen` on a vague issue; at the start of each fresh phase session use `recall` to rebuild where the last one stopped.

   **Talk or automate?** Ask what is known about what the manager wants and why (superpowers `brainstorming` opens with this test). If the issues say what and why, go straight to the design page and let the agents draft it: this is the automated route. If something that matters is missing, or the manager says "let's talk it through", run `brainstorming` with them first: questions, two or three approaches in a message of their own, and the one they pick. Its result is not a second document; it is what goes into the design page's **After** and **Your decisions**. `brainstorming` settles *what and why* with the manager. `architect` and `arena` (step 3) settle the *shape of the code*, with agents; one does not replace the other.
2. **Design page.** One screen, written so the manager could explain it to a teammate without reading code:
   - **Today:** how it works now, built with pstack `teach` (it runs `how` and `why`; where it says to write through `unslop`, use your own writing-style skill instead), one diagram at a time, with one real example walked through it. Start from the repo's feature map (`verify-<app>/features/`, its "Where it lives in code" sections). Every claim about today's code comes from reading the code in this step; otherwise say "not checked".
   - **After:** the same example walked through the new design.
   - **New words:** at most 5, one plain line each.
   - **Your decisions:** the 2-3 calls only the manager can make (what it does, what users see, the rules), each with pros, cons and a pick. The owner picks; when it hesitates or the call is critical, ask the second reviewer (see TOOLS.md) with the problem, the files and the manager's criteria, the options so far but not the owner's pick, and an invitation to propose its own. Show both, disagreements and any new option first; the owner still makes the call and says why.
   - **Who notices:** only for a change about errors, alerts or logs. Read how the team learns of a failure today (an email and its subject, a dashboard, a log someone reads) and name the channel the change will use. A line in a console nobody reads is not a signal; if the issue says "log", check that this is where people look before copying the word. Settle it as one of **Your decisions** when the channels differ.
   - **What I'll decide on my own:** the smaller calls the owner expects to make.
   - **Test plan:** one row per behaviour: what should happen, tried as which user, what the manager would see, the check that proves it.
   - **Say it back:** the manager writes one sentence on what is being built; the owner confirms or corrects. That sentence is **the go**, and the only approval during the run.

   Save it where the manager keeps design notes. Show it as an HTML page when it has diagrams.

## Night: build to PR-ready (no stops)
A run never ends its turn while a dispatched agent is still out: dispatch in the foreground, or wait inside the turn (check the agents are done before writing anything that sounds like a pause). Ending the turn with agents running stalls the night until someone nudges it.

Keep a decision log for the whole night with `show-me-your-work`: one row per decision (what, why, evidence, result), kept local, never committed to a shared repo. The morning report's "Choices I made without you" is written from it.

3. **Code shape** (only when the shape is unclear; a settled design gets one sketch). pstack `architect` as shipped: ground with `how`, then `arena` with at least two structurally different sketches (types, signatures, which module owns what), pick a base, graft the best of the others, build against the sketch. Runners are Sonnet; **Opus is the judge**. When Opus hesitates or the shape is critical, the second reviewer reviews the same candidates against the same rubric, free to propose a shape of its own; Opus decides with both in view. The manager's criteria from the design page go into the arena rubric. For a large migration or work reviewed after stepping away, use `figure-it-out` as the playbook.
4. **Plan.** superpowers `writing-plans`: blocking first steps, independent workstreams (disjoint files), shared files (split, or one owner at a time). Each task ends in something checkable.
5. **Build.** Run the plan with superpowers `subagent-driven-development`: a fresh engineer per task and a review after each. As few Sonnet engineers as the work needs (at most 5, each in its own worktree: superpowers `using-git-worktrees`, rolling start), tests first (superpowers `test-driven-development`, and `principle-test-behavior-not-implementation`), never two writers on one file. On refactors, `principle-subtract-before-you-add` and `principle-laziness-protocol`. Every engineer brief says two things: log each choice that could have gone another way with `show-me-your-work` (an engineer's silent choices cannot reach the report); and look in the repo for existing test helpers and stubs and extend them before building a new harness. The owner reviews every diff before merging. One or two status lines after each merge (pstack `ketchup`), no stopping. Where a skill in `vendor/` tells you to use `finishing-a-development-branch` or `executing-plans`, skip it (step 9 is how the branch ends; engineers are always subagents).
6. **Prove it on the real app.** A separate Sonnet verifier (never the engineer) runs `verify-<app>` against the test plan's rows. Rules for every check:
   - Compare against production: its result first, ours beside it.
   - Check what the app **did** (which tool, which folder, how many hits), not only whether the answer reads right.
   - Zero hits, an empty search or a skipped tool is a failure even if the answer "passes".
   - Test as the users who would really hit it, not only the admin.
   - Probe outside dependencies first (VPN, the model endpoint, a database). Blocked is reported as blocked, never as pass.

   A failure goes back to step 5. A repo with no `verify-<app>`: offer to build it first with `create-verification-skill`.
7. **Review, all in parallel, on by default:**
   - superpowers' final whole-branch review (Opus): matches the design page, parts fit, bugs, the repo's rules.
   - pr-review-toolkit's `pr-test-analyzer` and `silent-failure-hunter` (Sonnet), always.
   - `type-design-analyzer`, `comment-analyzer` and `code-simplifier` (one combined Sonnet agent) when the change adds data shapes or comments.
   - pstack `interrogate` (a Claude attacker; add a second-reviewer attacker only when the change is critical: login, permissions, personal or patient data, secrets, or a migration): only findings a run proves survive.
   - `blast-radius` when the change touches shared code: what it could break elsewhere, proven by running code.
   - For the critical list (login, permissions, retries, state machines, migrations), add `create-formal-verification-skill` alongside the attacker.
   - `swarm` only for a broad coverage pass that one agent cannot do; it counts against the agent ceiling.
   - The built-in `/security-review` when the change touches login, permissions, personal or patient data, or secrets.

   Skip any of these only when the manager says "don't" for this run.
8. **Fix.** The owner checks each finding against the code (superpowers `receiving-code-review`) and drops false ones with a one-line reason. **Budget rule:** fix a finding only if it is Critical, breaks the issue's "Done when", or breaks a constraint the design page states; everything else goes to "Found, not fixed" in the report with its ready-to-paste text, so a small issue does not grow into a large PR. One Sonnet fixer by default ("touch only what the item names; flag anything shared"); parallel fixers only for large groups with no shared files. Full test suite, every CI job locally (`.github/workflows/`), one re-review of the fixes, one verifier run on the touched features. New must-fixes get one more round, then go in the report. For a bug issue, run superpowers `systematic-debugging` before changing code, and `principle-fix-root-causes` for each fix. Before saying "done": `principle-prove-it-works`, and run the final test and CI commands fresh in that same message and read their output; a pass from an earlier message does not count.
9. **Push the branch** (allowed). Do not open the PR.

## Morning: the report (the manager reads, tests, opens the PR)
10. **The report** is an HTML page, pstack `ketchup` with a walkthrough GIF. First screen, nothing above it:
    1. What changed, 3 lines, plain words.
    2. The walkthrough GIF on the real app, made with `pr-writeup` (`scripts/shots.ts`); start the app first. If the app cannot start, say a GIF is owed and why, not just "skipped".
    3. **Choices I made without you:** one line each with the reason, written from the `show-me-your-work` log. The manager approves, changes or drops each before opening the PR.
    4. What the manager needs to do: a 5-10 step localhost click-through with what to expect, production steps (migrations, settings, flags, which account), the PR.
    5. What is proven: one row per claim, marked **seen**, **inferred** or **not checked** (not-checked rows first). Nothing is "verified" unless seen.
    6. **Parts used:** every skill or agent file that was read (owner or subagent) and every part the flow names for these steps that was skipped, with the reason in a few words.

    Also ready to paste, since the manager opens the PR: the **PR description** and any **one-off step outside the code** the change needs (a cleanup query for rows already saved, a setting, a key renewal) with who runs it and the backup it needs. Write the description with the `pr-writeup` skill (body shape, draft check, GIF and screenshot scripts). If the repo has its own PR skill or template (for example a `pr-issue` skill), follow its repo rules (branch and title, labels, tracker links) on top, and compare the draft with its required sections one by one. Name anything owed that could not be made (for example a GIF with no running app) in the draft and in the report. Findings the owner chose not to fix go under "Found, not fixed".

    Folded underneath: review findings and fixes, tests run, files changed, usage and models.

    **Last line of the report:** "Learning runs when you tell me the PR is open, and again when it merges." The run does not end at the push; steps 11 and 13 are part of it.

The night run stops at the pushed branch, so learning is tied to the two PR events, not to the end of the night. Each of steps 11 and 13 starts when the manager says the PR is open or merged (a new session in the repo is fine: read the design page, the decision log and the report), or when the PR status check shows it. Each gives the manager a short report headed **Learn: at PR open** or **Learn: at PR merge**, so it is clear which one it is.

11. **At PR open: report and learn.**
    - Report: the PR link, CI state, and what the manager changed on the way: which "Choices I made without you" they approved, changed or dropped, and edits to the description.
    - Learn: pstack `reflect` on the night run (what cost extra rounds or a rerun becomes a skill or a lessons edit). Do the manager's changes to the choices first; they show what the agents guess wrong.
12. **Watch the PR** (on the manager's go): CI and teammates' comments; fix and push. Never merge. PR screenshots go in the PR itself, never on a branch; crop to the change, with no names, emails or personal data.
13. **At PR merge: report and learn.**
    - Report: merged, the final diff against the pushed branch, every review comment and what it changed, anything the manager or a teammate fixed by hand after the push, and anything left under "Found, not fixed" that turned out to matter.
    - Learn: pstack `reflect` on what reviewers caught that our own review did not, and pstack `correct` when the same mistake shows up twice across runs or in review comments: turn it into a check that enforces it (lint, CI, test, script) before writing more text.

## How build runs write to the manager
- First line: what changed or what the manager needs to do. Chat replies under 150 words unless they ask for more.
- Bad news first; a bug never sits at the bottom of a table. "I was wrong" goes in the first line when it applies.
- No unexplained labels (bare issue numbers, internal terms without a gloss). One table at most per reply, every column named.
- A number keeps one meaning for the whole run; if the measure changes, show old and new side by side.
- Long sessions drift: each phase (day, night, morning fixes) starts in a fresh session from the design page.

## Running a phase on its own
Do the phase the manager named, then stop. Before dispatching subagents, read `personal-lessons.md` in this folder and the repo's `.superpowers/LESSONS.md`, if they exist.
- "Teach me X" / "how does X work": pstack `teach`.
- "Design page for X": step 2 only.
- `architect` or `arena`: step 3 only, return the design, don't build.
- "Build this" with an agreed design page: steps 3-10.
- "Verify X": step 6 for X only. "Update / audit the verify skill": pstack `maintain-verification-skill` (weekly or after big app changes, and before a build run if the app moved a lot).
- "Review this branch or PR": step 7 plus step 8's triage; stop with the list. Fix only on the manager's go.
- "Fix these": step 8.
- "The PR is open": step 11. "Watch the PR": step 12, on the manager's go. "It merged": step 13.
- "Sharpen X": pstack `sharpen`. "Where did I leave off": pstack `recall`.

## Models for subagents
Haiku for reading and triage; Sonnet for engineers, arena runners, verifiers, reviewers, checkers and fixers; Opus for superpowers' final review, judgment-heavy prose, and `code-reviewer` when it runs. A second reviewer (another model) only as a second opinion, never the only reviewer. Always pass `model` explicitly on every dispatch. Effort: judges and reviewers (the Opus judge, `interrogate`, the step 7 reviewers) run at `high`; engineers, runners, workers, fixers and verifiers run at the session's own effort, capped at `high` (in the desktop app read it with `get_session` `self`, elsewhere use the effort the session was started with, and pass it as `effort`); cheap reading stays `medium`. Per-role settings for pstack go in `~/.claude/rules/pstack-models.md` (see TOOLS.md).

## Stop and ask the manager only for
- The design page's go, and opening the PR.
- Irreversible or outward-facing steps: merging, deploying, running a migration on any shared or remote database, sending anything to anyone.
- Security, student-data or patient-data decisions.
- A real blocker the agents cannot resolve after two tries.

Everything else that is reversible, decide and list under "Choices I made without you" (`principle-never-block-on-the-human`).

## Shared repos
In a repo shared with a team, do not commit design pages, plans, reports, status files, the decision log or a new `verify-<app>` skill without the manager's say-so; keep them local (add their folders to `.git/info/exclude`).
