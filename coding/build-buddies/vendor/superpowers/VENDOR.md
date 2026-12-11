# superpowers (vendored copy)

- **Source:** https://github.com/obra/superpowers
- **Author:** Jesse Vincent. **Licence:** MIT (see `LICENSE`)
- **Version copied:** 7.0.2 (released 2026-11-03)
- **Copied on:** 2026-12-10. Only `skills/`, `LICENSE`, `README.md`, `RELEASE-NOTES.md` and `.claude-plugin/` are kept; the plugin's session-start hook, tests, docs and other-tool packaging are left out so that copying this folder cannot change a session by itself.
- **Checked against upstream 2026-12-11:** still current (7.0.2); nothing newer to take.
- **Update:** run `python ../../bin/plugin_watch.py`; if it reports changes worth having, copy the new `skills/` over this folder and update this file and `../vendor.json`.

## Trimmed on 2026-12-10
Kept 8 of 15: `brainstorming`, `writing-plans`, `subagent-driven-development`, `test-driven-development`, `requesting-code-review`, `receiving-code-review`, `systematic-debugging`, `using-git-worktrees`.

- **Removed:** `finishing-a-development-branch`, `verification-before-completion`, `dispatching-parallel-agents`, `executing-plans`, `using-superpowers`, `diagnosing-superpowers`, `writing-skills`
- Kept skills still point to `finishing-a-development-branch` (merge or open a PR) and `executing-plans`. Do not follow those: the flow pushes the branch and never opens the PR (step 9), and engineers always run as subagents.
