# Desk

A daily research desk: a compact browsable page of recent papers, tech news and academy news, scored against your projects. Setup: [SETUP.md](SETUP.md). Code and config are in `bin/` (run commands from there). Generated `work/`, `out/` and `.cache/` go to the configured `dataDir`. Papers come from the shared `research-sources` skill.

Python fetches, scores, reads full text, fetches images and renders. Claude does one short pick-and-write step.

```
python prepare.py --date YYYY-MM-DD    # free. Writes work/<date>/brief_input.json (about 10k tokens)
(Claude)  read WRITING.md + brief_input.json, write work/<date>/content.json (about 7k tokens)
python build.py --date YYYY-MM-DD      # validate, fetch images, render, update archive.js and days.js
```

Output goes to `outputDir`: `YYYY-MM-DD.html`, `desk.css`, `desk.js`, `archive.js`, `days.js`, `img/<date>/`. "Go to day" opens the right page from `days.js`.

Open the pages from a real browser (file:// works). A previewer that renders local files as a static snapshot will not load the shared script, style and archive files.

## Files
| File | Job |
|---|---|
| `sources.json`, `queries.json`, `profile.json` | What to read and what counts as relevant. Shipped as neutral starters; your own copies are `personal-profile.json`, `personal-queries.json`, `personal-sources.json`. |
| `fetch_all.py`, `articles.py`, `fulltext.py` | Feeds and paper APIs, publisher lead text, open-access full text (Europe PMC XML, arXiv HTML). |
| `score.py` | 0.7 x embedding (local MiniLM) + 0.3 x keywords. Picks candidates. Reserves 3 tech slots for the LLM-stack beat. |
| `dry_run.py`, `prepare.py` | The free half of the pipeline. `prepare.py` also marks a run `degraded` if over 30% of sources fail. |
| `WRITING.md` | The instructions Claude follows: picking, schema, glance fields, charts, style, honesty. |
| `validate.py`, `chartlib.py`, `images.py`, `render.py`, `build.py` | Checks, 7 chart types in a fixed slot, images, page, archive. |
| `template/desk.css`, `template/desk.js` | The shared look and behavior. |
| `common.py`, `desk_io.py` | Settings and paths (`personal-config.json`), `archive.js` and `days.js`. |
| `activity.py`, `seen_index.py` | Recent project activity and what you have already seen. Both optional. |

## Known limits
- Google News links cannot be resolved without JavaScript, so those items arrive as headlines only. The writer is told to avoid them, and a thin card must say so.
- Some university and hospital news sites return 403 to scripts. Do not try to get around it.
- No PDF reader. Papers with no PMC or arXiv full text fall back to the abstract.
- Papers are not remembered across days except through `archive.js`, so a long look-back window could repeat a paper until it is shown once.
- The validator counts "Dr." as a sentence end (harmless warning).

## Model
Use Sonnet for the pick-and-write step.
