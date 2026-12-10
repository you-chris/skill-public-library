# Setting up zotlit-analysis

This skill adds an AI analysis to every new literature note that the Obsidian plugin ZotLit creates from your Zotero library. Several separate pieces have to line up, so this guide goes in order. Each step says how to check it before you move on.

```
Zotero (your library, PDFs)
   |  ZotLit reads it
Obsidian + ZotLit plugin  -- creates a literature note per paper --+
   |                                                                |
zotlit-ai-analysis plugin (in obsidian-plugin/) sees the new note   |
   |  runs                                                          |
bin/processor.py  -- reads the PDF + your vault notes --> headless `claude` --> writes the analysis into the note
```

## What you need

| Piece | Why | Check |
|---|---|---|
| Zotero (desktop) with your papers and PDFs stored locally | the source library | the PDF opens in Zotero |
| Obsidian (desktop; ZotLit is desktop-only) | where the notes live | `ZotLit` appears under Community plugins |
| The ZotLit Obsidian plugin | creates one literature note per paper | the command `ZotLit: Open literature note quick switcher` exists |
| Claude Code (`claude` on your PATH) | does the analysis, headless | `claude --version` |
| Python 3.10+ with `pypdf` and `Pillow` (`pip install -r requirements.txt`) | reads the PDF and cuts figures | `python -c "import pypdf, PIL"` |
| `pdftoppm` (Poppler; optional) | only for the System Breakdown's figure and table images | `pdftoppm -v`, or set its full path in the config |
| `pdfplumber` (optional) | tighter figure crops in the System Breakdown | `python -c "import pdfplumber"` |

Better BibTeX is not needed by this skill. ZotLit's own docs recommend it if you cite from Obsidian while writing.

## 1. Zotero and ZotLit

Follow the current official docs for the parts that belong to ZotLit; they change between versions: <https://zotlit.com/docs>. In short, as of the 12/2026 docs:

1. Install the ZotLit plugin in Obsidian (Settings, Community plugins, Browse, "ZotLit"). Optionally install the ZotLit Companion add-on in Zotero (<https://zotlit.com/docs/install-companion>) for live updates and the Zotero right-click menu.
2. In ZotLit's settings tab, if it says Zotero was not found, point it at your Zotero data folder (Zotero, Settings, Advanced, Data Directory Location). It should then show a green check and your item count.
3. Set the folder where literature notes are created. This skill's examples use `Literature/Papers` (the author's vault uses `05-Literature/Papers`). Whatever you pick, use the same value in steps 3 and 4 below.
4. Create a note for one paper: Ctrl+P, `ZotLit: Open literature note quick switcher`, type part of the title, Enter.

**The note must carry these things.** The processor finds the paper and its PDF from them, and refuses to run without them. ZotLit's default literature-note profile produces all of them (checked against ZotLit 2.0.1). If you customise the template, keep them:

```markdown
---
title: "The paper title"
citekey: smith2024example
zotero-key: ABCD1234
---
# The paper title

[Zotero](zotero://select/library/items/ABCD1234) [Smith - 2024 - Example.pdf](file:///C:/Users/you/Zotero/storage/XXXX/Smith%20-%202024%20-%20Example.pdf)

%%zt-managed%%

%%/zt-managed%%
```

- `citekey` and `zotero-key` in the frontmatter. The citekey must be unique across the literature folder; a duplicate is skipped.
- A markdown link to the PDF whose target is a `file:///...pdf` URL.
- The `%%zt-managed%%` ... `%%/zt-managed%%` region. The analysis is inserted right after it, and the region itself is left out when the note is used as context for other papers.

**Check:** the note exists, opens in Obsidian, and the PDF link opens the PDF.

## 2. The analysis plugin (inside Obsidian)

The plugin in this skill's `obsidian-plugin/` folder watches for new ZotLit notes and runs the processor.

1. Create the folder `<your vault>/.obsidian/plugins/zotlit-ai-analysis/` and copy `main.js`, `manifest.json` and `styles.css` from `obsidian-plugin/` into it.
2. Copy `data.example.json` there as `data.json` and edit it:
   - `literatureFolder`: the same folder as in step 1.3 above.
   - `pythonExecutable`: the Python that has `pypdf` and `Pillow`.
   - `processorPath`: full path to this skill's `bin/processor.py`.
   - `configPath`: full path to `bin/personal-config.json` (step 3).
   - `enabled`: `true` turns on automatic analysis of new notes. Use `false` to use the commands only.
3. In Obsidian: Settings, Community plugins, turn on "ZotLit AI Analysis". Restart Obsidian once.

On start-up the plugin runs `processor.py ensure-seeded`. That records every literature note that already exists as "pre-existing", so only notes created afterwards get an automatic analysis, never your old library. **Check:** the workflow log in your data folder (step 3) shows a `seed_complete` line.

## 3. The processor config

Copy `bin/config.example.json` to `bin/personal-config.json` and edit it. (`personal-*` files are never synced or published; the example file is the template.)

| Key | What to set |
|---|---|
| `vaultPath` | full path to your Obsidian vault |
| `literatureFolder` | where ZotLit puts literature notes, relative to the vault |
| `paperAssetsFolder` | where System Breakdown figure and table images go, relative to the vault |
| `dataDir`, `stateFile`, `logFile` | where the inventory, the log and temporary run files go. Keep them outside any git repo |
| `claudeExecutable` | `claude`, or the full path |
| `model`, `automaticModel`, `regenerationModel`, `systemBreakdownModel`, `questionModel`, `refusalFallbackModel` | Claude model aliases. The shipped template uses `sonnet` everywhere; the fallback is used if the cheaper model refuses to score a sensitive paper |
| `pdftoppmExecutable` | full path to `pdftoppm`, or empty to use PATH |
| `projectContextFolder` | optional. A folder of short project-summary notes (one per project of yours). Paper analyses then link to them first. `null` to skip |
| `guidanceFiles` | optional. Notes to include in full in every prompt, for voice and preferences, for example `[{"path": "Notes/About me.md", "heading": "About me"}]` |
| `contextFolders`, `fastContextFolders` | vault folders searched for notes related to a paper. The literature folder is searched only in the deeper mode |

Paths may use `~` and may be relative to the `bin` folder.

**The "How it relates to your work" part.** The analysis connects each paper to your own work. It can only do that with something to read: either a `projectContextFolder` and `guidanceFiles`, or the fallback `references/personal-context.md` (copy `references/context-profile.example.md` and fill it in). With none of these it still writes the ranking and the analysis, and says nothing about your projects rather than inventing connections.

**Check, without spending anything:**

```powershell
python "<skill folder>/bin/processor.py" --config "<skill folder>/bin/personal-config.json" status
python "<skill folder>/bin/processor.py" --config "<skill folder>/bin/personal-config.json" process --note "<full path to one literature note>" --dry-run
```

`status` prints counts by state. `--dry-run` runs every check (identity, duplicate, PDF readable, unchanged) and stops before the model call. In Obsidian the same dry run is the command `ZotLit AI Analysis: dry-run active note`.

## 4. Use it

- **Automatic:** create a literature note with ZotLit. A few seconds later a progress notice appears and the analysis is added below the managed region. Notes the plugin did not see being created are never touched.
- **From Obsidian** (Ctrl+P): process, re-run, regenerate (deeper), System Breakdown, and answer a question from the PDF (put the cursor inside a `> [!zotlit-question]` callout first).
- **In chat:** `/zotlit-analysis`, or ask Claude to re-run an analysis. Claude runs the processor; it never writes an analysis by hand.

Your own writing in the note is protected: the processor only replaces blocks it owns (marked with `<!-- academic-analysis:start ... -->`), and it checks the output before writing.

## When something goes wrong

Everything is logged as one JSON line per event in `logFile`. The common causes:

- **`missing_citekey`, or `pdf_not_found` (logged as `process_deferred`):** the note lacks `citekey`/`zotero-key`, or its `file:///...pdf` link does not point at a file that exists (see step 1). Obsidian's re-run command tries again once you fix the link.
- **PDF named `undefined`:** Zotero sometimes saves a real PDF under that name. The processor checks the file's first bytes (`%PDF-`), not its name, so this works; do not rename it.
- **A PDF whose filename has spaces or parentheses:** both work. The link target must end in `.pdf`, and spaces may be written `%20`.
- **"text extraction is too sparse; OCR is required":** the PDF is a scan. Run OCR on it in Zotero first.
- **Skipped as `analysis_marker_present`, `duplicate_citekey`, `outside_literature_folder`, `state_preexisting`:** the note already has an analysis, shares a citekey with another note, is not under `literatureFolder`, or existed before the first seed. Use the re-run or regenerate command for the first, fix the cause for the others.
- **The model refuses the 0 to 3 scorecard on a sensitive paper:** if `refusalFallbackModel` is a different model from `model`, the processor retries once with it. The shipped template uses the same model for both, so set a stronger one if this happens to you.
- **Nothing happens on a new note:** the plugin is off or `enabled` is `false`, the note is outside `literatureFolder`, or the citekey was seeded as pre-existing. Check the log.
- **A paper was saved by `research-sources keep` (tag `claude-find`):** it has no literature note until you create one with ZotLit.
