# Setting up chris-desk

The desk builds one browsable page a day: a few recent papers, tech news and academy (institutional) news, scored against *your* projects and skipping anything you have already seen. Python does the fetching, scoring and rendering for free; Claude does one short pick-and-write step.

## What you need

| Piece | Why |
|---|---|
| Python 3.10+ and `pip install -r requirements.txt` | numpy and fastembed (a small local embedding model, downloaded once, about 90 MB) score items against your projects; Pillow and BeautifulSoup fetch images and publisher text |
| The `research-sources` skill, installed next to this one | searches Europe PMC, OpenAlex and arXiv for papers, and saves the day's papers to Zotero (best effort) |
| Claude Code | runs the pick-and-write step (`/chris-desk`) |
| Internet access | feeds and paper APIs |

No API keys are needed for the desk itself.

## 1. Settings

Copy `bin/config.example.json` to `bin/personal-config.json`. Only `deskName`, `dataDir` and `outputDir` matter at first:

| Key | What it does |
|---|---|
| `deskName` | wordmark and page title |
| `dataDir` | where `work/`, `out/` and `.cache/` go. Keep it outside git. The `CHRIS_DESK_DATA` environment variable overrides it |
| `outputDir` | where finished pages go (default `<dataDir>/pages`). Open them from a real browser; `file://` works |
| `vaultPath` | optional: an Obsidian vault. The folders below are relative to it |
| `contextsFolder` | optional: one note per project. If a project in your profile names a `context` file there, its text is used for scoring instead of the profile's own text |
| `literaturePapersFolder` | optional: notes with a `title:` line and DOIs. Papers already there are never offered |
| `sessionLogsFolder`, `todoFolder` | optional: recent notes that mention a project (by its `activity_terms`) add up to +0.15 to that project's paper scores |
| `oldBriefDir`, `oldIndexFile` | optional: pages and an index from an earlier tool, used for de-duplication and the "Go to day" menu |
| `modelCacheDir` | where the embedding model is stored |
| `researchSourcesScript` | only if `research-sources` is not installed next to this skill |

Leave any optional key `null` and that feature is simply off.

## 2. Say what you care about

Copy these three files and edit the copies (the desk uses a `personal-` file when it exists, and `personal-*` is never synced):

- `bin/profile.json` to `bin/personal-profile.json`: your projects (a sentence of text, keywords, and `activity_terms`), general interests, preferred venues. This is what "relevant" means.
- `bin/queries.json` to `bin/personal-queries.json`: the paper searches, each tied to a project. `q` goes to Europe PMC and OpenAlex; `arxiv` is a separate arXiv query.
- `bin/sources.json` to `bin/personal-sources.json`: the news, academy and journal feeds. Add or remove freely.

## 3. Run it

```powershell
cd "<skill folder>/bin"
python -X utf8 prepare.py --date 2026-01-31
```

It takes 1 to 2 minutes and writes `<dataDir>/work/2026-01-31/brief_input.json` (the first run also downloads the embedding model). **Check:** the last line says `Wrote ...brief_input.json`. Then in Claude Code run `/chris-desk`: it reads `WRITING.md` and that file, writes `content.json`, and runs `build.py`, which validates, fetches images and renders the page into `outputDir`.

## When something goes wrong

- **`pipeline.degraded` is true:** more than 30% of sources failed (network trouble). The skill re-runs once, then stops rather than writing from thin data.
- **A source keeps failing:** remove it from your sources file. Some sites (for example university news sites) refuse scripts with 403; do not try to get around that.
- **Google News items arrive as headlines only:** their links cannot be followed without JavaScript. The writer avoids them, and a thin card says so.
- **Papers with no PubMed Central or arXiv full text** fall back to the abstract.
- **Nothing is ever repeated:** a paper shown once goes into `archive.js` and is skipped afterwards. Delete the entry to see it again.
