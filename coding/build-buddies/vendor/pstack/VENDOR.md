# pstack (vendored copy)

- **Source:** https://github.com/cursor/plugins, folder `harness/pstack/claude-code`
- **Author:** Lauren Tan. **Licence:** MIT (see `LICENSE`)
- **Version copied:** 0.15.36 (upstream commit c742dd6, 2026-10-27)
- **Copied on:** 2026-12-10, unchanged, minus the plugin manager's `.in_use` marker
- **Checked against upstream 2026-12-11:** upstream is 0.15.51; nothing taken, every skill stays at 0.15.36. Why: from the 0.15.4x releases `how`, `why`, `reflect` and `architect` no longer read their lines in the per-role models file, which this flow relies on, so a full update would change who runs them. Not taken either: `/no-prose`, `/reframe`, and the native-Windows fix for `statechart` (left out). `bin/plugin_watch.py` will keep listing these changes as notable.
- **Update:** run `python ../../bin/plugin_watch.py`; if it reports changes worth having, copy the new version over this folder and update this file and `../vendor.json`.

## Trimmed on 2026-12-10
Kept: the skills used in more than one session of real work, plus what the flow depends on (27 of 58). When copying a newer version over this folder, copy only the kept skills, and leave out the rest.

- **Removed skills:** `statechart` (rarely the right check; needs a hand-written TLA+ model and Java; the flow's step 7 names `create-formal-verification-skill` instead), `poteto-mode`, `poteto-help`, `setup-pstack`, `no-comments`, `unslop`, `tdd`, `technical-writing`, `benchmark-checklist`, `typescript-best-practices`, `automate-me`, `ketchup-video`, `make-bot-ui`
- **Removed principle skills (18 of 24):** `guard-the-context-window`, `separate-before-serializing-shared-state`, `attack-the-premise`, `boundary-discipline`, `build-the-lever`, `encode-lessons-in-structure`, `exhaust-the-design-space`, `experience-first`, `explain-the-number`, `foundational-thinking`, `make-operations-idempotent`, `migrate-callers-then-delete-legacy-apis`, `minimize-reader-load`, `model-the-domain`, `outcome-oriented-execution`, `redesign-from-first-principles`, `sequence-verifiable-units`, `type-system-discipline`
- **Also removed:** `agents/poteto-agent.md`, `agents/comment-sicko.md` (used only by `poteto-mode` and `no-comments`) and `docs/guide/` (the author's long user guide). `docs/harness/claude-code.md` (the adapter) stays.
- Kept skills still mention some removed ones (`poteto-mode`, `unslop`, `automate-me`, `separate-before-serializing-shared-state`). Skip those mentions; TOOLS.md says what to use instead.
