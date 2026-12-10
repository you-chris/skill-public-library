# Setup

Runs the first time someone uses the kit, and again when they say "change my ppt-partner settings". `<kit>` below is this kit's folder.

## 1. Check the computer
Run `python <kit>/tools/doctor.py`. It also says whether a workspace already exists (a re-run) or not (a first setup), so don't check `~/.ppt-partner.json` separately. Fix anything marked MISSING before going on; usually that's `pip install -r <kit>/requirements.txt`. If no renderer is found, say the kit can still build decks but can't check them until PowerPoint or LibreOffice is installed.

## 2. Pick a mode
Say once, in these words or close: "Everything you choose here is a starting point, not a rule. In any deck you can just ask for something else, and you can change any answer later by saying 'change my ppt-partner settings'." Then ask (in Claude Code, the multiple-choice picker; in Codex, a numbered list):

**How do you want to set up?**
1. **Quick: set me up like Chris, then add my own stuff** (recommended, about 2 minutes). Chris You's defaults for everything, and you bring your own template and your best slides.
2. **Full walkthrough** (about 5 minutes). Every choice, one at a time, with preview images.

Re-running setup: show their current answer with each question and keep it if they don't change it.

## 3a. Quick mode
Defaults: workspace `Documents/ppt-partner`, Balanced text (Chris's density), Chris's writing rules, revise in place with a backup, keep 3 backups, ask before cleanup, pitch in text (no wireframe images). Tell them these in two lines, then ask only three things, one at a time:

1. **Your template.** "Do you have a PowerPoint template you want your decks in (your own, your school's or company's)? Point me to the .potx or .pptx file." If none: "Then your decks use Chris's clean navy-and-mint look, with no logos." Never offer or suggest an institution's template.
2. **Your best slides.** "Any slides or decks you're proud of? Point me to the files or a folder. I'll copy their layouts first, before Chris's examples." Optional. Also ask if they have rougher old decks to bring in for reference (those go to `past-decks/`).
3. **Your name on slides (optional).** "Want a small footer on every slide, like your name, logo or org? Point me to an image, or skip." Many users are individuals with no org; skipping is normal.

Then run step 4 with those answers and skip the style check (offer it in one line: "I can also render three sample slides in your style; it costs a few images to check. Want it?"). Go to step 6.

## 3b. Full walkthrough
Ask one question at a time. When a question has a preview image, open it for them so it pops up on screen (Windows: `start "" "<path>"`, Mac: `open "<path>"`), then ask.

1. **Where should your decks live?** `Documents/ppt-partner` (recommended) / somewhere else (ask for the path). If they pick a synced folder (OneDrive, Dropbox), say that works but sync can lock a deck while it's open.
2. **Your template(s).** As quick-mode question 1; they can give several. Then ask whether they'd also like Chris's look available as a second option (`chris`).
3. **Your best slides and old decks.** As quick-mode question 2.
4. **Footer.** As quick-mode question 3.
5. **How much text on your slides?** Open `presets/presets.png` (top row Minimal text, middle Balanced, bottom Text-heavy). Options: **Balanced: how Chris You, who built this kit, works** (recommended) / **Minimal text:** presentation-first, made to be seen from across a room / **Text-heavy:** reading-first, makes sense with no one presenting. Add: "One deck can be more or less wordy than your default just by asking."
6. **When revising a deck:** edit the same file in place, with a backup first (recommended) / save each version as a new file (`deck v2.pptx`).
7. **Backups to keep per deck:** 3 (recommended) / 10 / all. Snapshots of their own hand edits are always kept.
8. **When a deck is finished:** ask me before deleting drafts and renders (recommended) / clean them up automatically / never delete anything.
9. **Writing style for slide text and speaker notes.** **Chris You's writing rules: plain, specific, no AI tells** (recommended; show the bullets from `writing-chris.md` if they want to see them) / **Describe your own:** ask two short questions (how formal, and anything they always or never do) or ask for a paragraph they wrote; after writing the workspace, rewrite the Writing section of their `style.md` to match and show it to them / **Use a writing skill or file I already have** (pass it as `--writing-guide`).

## 4. Write it
One command, with their answers (leave out anything that's the default):

```
python <kit>/setup/setup_workspace.py --workspace "<folder>" --preset <minimal-text|balanced|text-heavy> [--template "<.potx/.pptx>" ...] [--looks chris] [--good "<deck or folder>" ...] [--import "<deck or folder>" ...] [--footer "<image>"] --revisions <in-place|new-file> --keep-backups <n, 0 = all> --cleanup <ask|auto|never> [--writing-guide "<skill or file>"]
```

`--template` copies each template into the workspace's `templates/` and makes it the default look. Pass `--looks chris` too only when they want Chris's look as well; with no template, the look is `chris`. On a re-run add `--update`. The script copies `workspace-starter/` into the folder, writes their answers, builds `style.md` from the preset plus the Writing section, and records the kit and workspace in `~/.ppt-partner.json`. It refuses to overwrite an existing workspace without `--update`.

## 5. Style check (optional)
Full mode: offer it. Quick mode: only if they said yes. For their look, run `python <kit>/setup/style_check.py <preset> --base <chris, or the path of their template in the workspace's templates/>` (it writes into the workspace's `archive/style-check/`), then `python <kit>/tools/render.py "<that deck>" --sheet`, and show them `renders/sheet.png`. Say it's three sample slides in their style, that anything that looks off goes into `style.md` now, and that real decks vary with the content.

## 6. Wrap up
Tell them where the workspace is; that `style.md` holds their whole style, is theirs to edit, and that the kit updates it on its own as it learns their taste; that they can drop more good slides into `my-examples/` or templates into `templates/` any time (then say "change my ppt-partner settings" to add a template as a look); and how to start: "help me with a deck", with an outline or notes. Then one line on models: the kit runs on whatever model the chat uses; Chris uses Claude Opus for decks, and a smaller model is fine for quick edits.
