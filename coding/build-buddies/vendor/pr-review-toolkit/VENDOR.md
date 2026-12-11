# pr-review-toolkit (vendored copy)

- **Source:** https://github.com/anthropics/claude-plugins-official, folder `plugins/pr-review-toolkit`
- **Author:** Anthropic. **Licence:** Apache 2.0 (see `LICENSE`)
- **Version copied:** 1.0.1 (last upstream change 2026-10-26)
- **Copied on:** 2026-12-10, unchanged, minus the plugin manager's `.in_use` marker
- **Checked against upstream 2026-12-11:** still current (1.0.1); nothing newer to take.
- **Update:** run `python ../../bin/plugin_watch.py`; if it reports changes worth having, copy the new version over this folder and update this file and `../vendor.json`.

## Trimmed on 2026-12-10
All six agents kept. Removed the `/review-pr` command (the flow does its own review fan-out in step 7).
