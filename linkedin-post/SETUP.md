# linkedin-post setup

1. **Plugin:** install the `stop-slop` plugin (the writing pass in Step 4 uses its skill).
2. **Python:** `pip install -r requirements.txt` (Pillow, for the slideshow PDF).
3. **Your details:** copy `bin/../config.example.json` to `personal-config.json` in this folder and fill it in:
   - `name`, `headline`: shown on the mock LinkedIn post.
   - `headshot`: path to a square photo (optional; the preview skips it if missing).
   - `vaultPath`: your notes folder; photo links in a draft's frontmatter are resolved against it.
   - `draftsFolder`: where drafts are saved, relative to `vaultPath`.
4. **Optional:** put your voice notes, site repo path and extra guardrails in `personal.md` (the skill reads it first). `personal*` files are never shared.

Try it: write a short draft with the post in a fenced block, then `python bin/preview.py "<draft.md>"`.
