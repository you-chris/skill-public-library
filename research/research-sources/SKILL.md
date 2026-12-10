---
name: research-sources
description: The catalog and search tool for academic research (papers, citations, trials, grants, open-access full text). Lists the scholarly sources it can reach, what each covers, which to use for what, and one script that queries them. Other skills that look up literature can use it as their minimum set instead of keeping their own source list. Not for news or tech articles. Trigger: /research-sources, "search the literature", "find papers on", "what sources can we search", or any skill step that needs a paper, citation, trial or grant lookup.
---

# research-sources

One place that says where academic search happens and how. Other skills can point here so they share one source list; downloaded skills (for example academic-research-skills) keep their own setup and are left alone.

**Personal settings.** Keys, your email and your ORCID live in `.env` in this skill's folder (template: `.env.example`). Anything else that is yours, such as local paths, which other skills use this one, or notes on your institution's access, goes in `personal.md` in the same folder. If `personal.md` exists, read it before using this skill. It is never shared.

**Rule for skills that search literature:** use `search.py` below and treat these sources as the minimum. A skill may add its own extra sources on top, but should not keep a separate copy of these clients. When a new source is worth having everywhere, add it here.

Not for news, blogs or tech press.

## The command

`<skill folder>` is the folder this `SKILL.md` is in (for example `~/.claude/skills/research-sources`). If your tool refuses `~` or `$HOME` (scheduled runs often do), use the full literal path. Each command prints JSON. Run each call as its own Bash call.

```
python "<skill folder>/bin/search.py" search "<query>" [--limit 15] [--since 2020 | --days 14] [--sort relevance|recent] [--full] [--sources default|all|wide|openalex,s2,...]
python "<skill folder>/bin/search.py" chase <DOI | arXiv id | OpenAlex W-id> [--direction both|refs|cited-by] [--limit 20]
python "<skill folder>/bin/search.py" trials "<query>" [--limit 10] [--status RECRUITING]
python "<skill folder>/bin/search.py" grants "<query>" [--limit 10] [--since 2020]
python "<skill folder>/bin/search.py" oa <DOI>
python "<skill folder>/bin/search.py" lookup <id> [<id> ...]
python "<skill folder>/bin/search.py" author [<ORCID | OpenAlex A-id | name>] [--limit 25] [--since 2020] [--sort recent|cited]
python "<skill folder>/bin/search.py" similar <id> [--limit 10] [--pool recent|all-cs]
python "<skill folder>/bin/search.py" fulltext <PMCID | PMID | DOI> [--max-chars 20000]
python "<skill folder>/bin/search.py" mesh "<term>"
python "<skill folder>/bin/search.py" metrics <PMID> [<PMID> ...]
python "<skill folder>/bin/search.py" keep <id> [<id> ...] --by <skill | chat> --why cited|read|requested [--dry-run]
python "<skill folder>/bin/search.py" status
```

An `<id>` can be a DOI, `PMID:123`, `PMC123`, an arXiv id (`2401.01234`) or an OpenAlex `W` id.

| Command | Does | Typical use |
|---|---|---|
| `search` | topic search across sources, merged and ranked; `--sort recent` = newest first (Semantic Scholar skipped, it can't sort by date) | literature scans, "what's new on X" |
| `chase` | references and cited-by for one paper (OpenAlex) | citation chasing |
| `lookup` | per id: metadata, `found_in` (Crossref / OpenAlex / Semantic Scholar), `verified`, citation counts, `is_retracted` | checking references are real, citation counts for a list |
| `author` | an author's works, newest or most cited; with no argument it uses `RESEARCH_ORCID` from `.env` | CV checks, what a collaborator publishes |
| `similar` | Semantic Scholar recommendations from one seed paper | "papers like this one" |
| `fulltext` | open-access text by section from Europe PMC (PMC articles), else an Unpaywall PDF link | reading a paper's methods |
| `mesh` | MeSH headings plus a ready PubMed clause | building precise PubMed queries |
| `metrics` | NIH iCite: citations, relative citation ratio, percentile | weighing a biomedical paper's influence |
| `trials`, `grants`, `oa` | ClinicalTrials.gov, NIH RePORTER, Unpaywall | as named |
| `keep` | saves papers into Zotero (see Keeping papers) | after citing or closely reading a paper |

- `search` queries every source in parallel, merges hits by DOI or title, and ranks them so papers several databases rank highly rise to the top. Each result has `title, authors, year, venue, doi, url, abstract (400 chars), citations, oa_pdf, sources, score`. `failed_sources` lists errors; `skipped_sources` lists sources that could not run (missing key, Zotero closed). A failed source never stops the others.
- `--sources default` is the first seven sources below; `all` adds Zotero; `wide` adds ERIC, OSF, CORE and Scopus to the default. The extra four are opt-in so default output never changes; name them (`--sources eric,scopus`) or use `wide`.
- `--days N` keeps only items from the last N days (overrides `--since`). `--full` adds exact `date`, `pmid`, `pmcid`, `arxiv_id`, `openalex_id`, `is_oa` where known, all authors and abstracts up to 2,500 characters. Without `--full` the output fields never change.
- A query starting `raw:` is sent to arXiv unchanged (e.g. `raw:cat:cs.AI AND abs:agent`); use it with `--sources arxiv`.
- `--no-cache` (before the subcommand) forces fresh calls. Otherwise responses are reused from `cache/`: 7 days, or 6 hours for `--sort recent` and `--days` searches.
- Search results are leads. Before a citation goes into a paper, verify it (check each DOI against Crossref with `lookup`).

## Sources

| Source | Name in `--sources` | Covers | Best for | Key | Free limit |
|---|---|---|---|---|---|
| OpenAlex | `openalex` | ~250M works, all fields, incl. ACM, IEEE, Elsevier, Springer | broad search, citation chasing (`chase`), author works | optional `OPENALEX_API_KEY` | daily budget; plenty for this use |
| Semantic Scholar | `s2` | ~200M papers, strong in CS and biomed; abstracts, citation counts | CS/HCI (CHI, CSCW, UIST), AI/ML | `S2_API_KEY` (without it, usually rate-limited and skipped) | 1 request/second with key |
| Crossref | `crossref` | every DOI-registered work; publisher metadata | checking a DOI or reference exists, ACM/IEEE metadata | none (`RESEARCH_EMAIL` gets the faster pool) | polite pool |
| Europe PMC | `europepmc` | PubMed, PMC full text, medRxiv/bioRxiv preprints | biomedical, clinical, preprints | none | generous |
| PubMed | `pubmed` | MEDLINE via NCBI E-utilities | clinical and health literature, MeSH-style queries (`vaccine[tiab] AND hesitancy`) | optional `NCBI_API_KEY` | 3/s keyless, 10/s with key |
| arXiv | `arxiv` | CS, AI, stats preprints | newest AI/LLM work | none | 1 request per 3 s (paced automatically) |
| IEEE Xplore | `ieee` | IEEE journals and conferences (TVCG, VR, ICHI) | IEEE venues directly, IEEE citation counts | `IEEE_API_KEY` (skipped without it) | ~200 calls/day |
| Zotero (local) | `zotero` | your own library | "do I already have this?" | none; Zotero must be open with Settings > Advanced > allow other applications to communicate | local |
| ClinicalTrials.gov | `trials` command | registered clinical trials | existing trials, recruiting studies | none | generous |
| NIH RePORTER | `grants` command | NIH-funded projects, PIs, abstracts, amounts | who is funded for what, grant landscape | none | generous |
| ERIC | `eric` | US education research (journals, reports, ED documents), with free full text for many | education and teaching research | none | no published number; spaced 0.5 s |
| OSF Preprints | `osf` | PsyArXiv, SocArXiv and other OSF preprint servers (via the SHARE/OSF search index) | psychology and social-science preprints | none | no published number; spaced 1 s |
| CORE | `core` | open-access full text from university repositories worldwide, incl. theses and reports | grey literature, dissertations | `CORE_API_KEY` (free, skipped without it) | about 10 requests/min; spaced 6.5 s |
| Scopus | `scopus` | Elsevier's index: ~90M records, journals and conferences in every field, incl. business and social science; full abstracts | a nameable review database, business journals, citation counts | `SCOPUS_API_KEY` (dev.elsevier.com); needs an institutional subscription and works only on that institution's network or VPN, skipped elsewhere | 9/s, 20,000 calls a week |
| Unpaywall | `oa` command | legal open-access copies by DOI | finding a free PDF | needs `RESEARCH_EMAIL` | 100k/day |

**Not available:** Google Scholar (no API), DBLP (serves scripts a bot check), ACM Digital Library (no public API), SSRN, Cochrane, PROSPERO. ACM papers are still found through Semantic Scholar, OpenAlex and Crossref. Embase, Web of Science, PsycINFO and CINAHL need institutional API access and are not wired in.

**Scopus queries:** plain words become `TITLE-ABS-KEY(w1 AND w2 ...)`; a query with Scopus field codes (`TITLE(...)`, `PUBYEAR > 2019`) is sent as written.

**Picking sources by field:**
- Clinical or health: `--sources pubmed,europepmc,openalex`, plus `trials` and `grants`.
- Education or teaching: add `eric`. Psychology: add `osf`. Business journals or a nameable review database: add `scopus`. Theses and grey literature: add `core`.
- HCI, CSCW, CS: `--sources s2,openalex,crossref,arxiv` (add `ieee` for IEEE venues).
- Unsure: the default.

## Keys and setup

- Keys live in `.env` in this skill's folder (never committed; template in `.env.example`). The owner pastes them in; never print them or put them in chat, logs or notes. `status` shows which are set without printing values.
- How to get each key: the comment lines in `.env.example`.
- Pacing and backoff are built in and shared by every run of the script at once (see Terms below); 429 retries back off 2, 4, 8 s. A skill may run it in a loop, but never fan it out in parallel to dodge the spacing.
- Semantic Scholar removes keys unused for about 60 days.

## Keeping papers (Zotero)

The response cache only saves API calls and is pruned (300 MB cap, oldest first). Papers worth keeping go to Zotero, where `search --sources zotero` (or `all`) finds them later.

- **When:** call `keep` when a skill **cites** a paper in something it writes (a note, a source list, a verified reference) or **reads** one closely (its full text or abstract, to shortlist it). Never for every search hit. Chat sessions use `--by chat`; the user asking for one is `--why requested`.
- **What it saves:** the full citation and abstract (Crossref by DOI, else OpenAlex), plus the PDF when a legal free copy exists (Unpaywall or arXiv). It goes to the **Research-Source Skill** collection with the tags `claude-find` and `found-by:<skill>`, and an Extra line naming the skill, the reason and the date. Better BibTeX gives it a citekey.
- **Zotero closed:** the paper waits in `keep_queue.jsonl` and is added on the next `keep` run while Zotero is open (`status` shows the queue). Papers already in Zotero (same DOI) are skipped.
- IEEE papers are saved from Crossref's metadata, not IEEE's API, so IEEE's no-storage terms are kept.
- One-time setup: a collection named exactly `Research-Source Skill` in Zotero. Without it, papers land in the library root, still tagged.

## Terms we follow

What each API's own terms or docs ask, and how the script meets it (read 2026-12-03; "unverified" = the official page couldn't be fetched, so the number comes from secondary sources and the script stays on the safe side).

| API | Limit and how the script keeps it | Other terms that matter |
|---|---|---|
| Semantic Scholar | 1 request/s cumulative with a key; spaced 1.6 s (network-jitter margin) | Keep the key private; no redistribution; credit Semantic Scholar in anything published from its data. It sometimes returns 429 even at 3 s spacing; backoff handles it |
| IEEE Xplore | key caps (10/s, 200/day per the key page); spaced 0.15 s, capped at 180/day | Show results only in response to a query: **IEEE responses are never cached**. Non-commercial research use within the institution; no redistribution, bulk harvesting or AI/ML training on IEEE content without written consent |
| OpenAlex | 10/s keyless, 30/s with key; complex boolean searches about 1/s; daily budget with a key. Spaced 0.12 s, searches 1.05 s | Data is CC0 |
| Crossref | polite pool (mailto sent): DOI lookups 10/s, queries 3/s, concurrency 3; spaced 0.12 s and 0.35 s | Send mailto and a User-Agent (done); caching encouraged |
| arXiv | one request every 3 s, one connection at a time, across all machines; spaced 3 s, one run at a time via the shared lock | Metadata may be stored; don't imply arXiv endorsement |
| NCBI E-utilities | 3/s keyless, 10/s with key, summed across machines; spaced 0.35 s / 0.12 s | Send `tool` and `email` (done); big jobs on weekends or 9 PM-5 AM ET |
| NIH RePORTER | no more than 1 request/s; spaced 1.1 s | Big pulls on weekends or 9 PM-5 AM ET; `limit` at most 500 |
| Europe PMC | about 10/s (unverified); spaced 0.2 s | none found |
| ClinicalTrials.gov | about 50/min (unverified); spaced 1.3 s | none found |
| Unpaywall | about 100,000 calls/day; email required (done) | none found |
| ERIC | no published number; spaced 0.5 s | public-domain US government metadata |
| OSF / SHARE | no published number; spaced 1 s | none found |
| CORE | free tier about 10 requests/min (unverified); spaced 6.5 s | free for non-commercial research; credit CORE |
| Scopus | 9 requests/s and 20,000 a week per key; spaced 0.15 s | Academic research only, by affiliates of the subscribing institution; **responses are never cached**; no public display or redistribution of Scopus data; credit Scopus in published work; no bulk mining (check your institution's text-and-data-mining terms) |

## Extending it

This is the base that research skills in your setup can count on. Skills use it however they need (a daily feed using newest-first, a reference checker using `lookup`, a CV tool using `author`).

- **Add to it** when a source or option would help more than one skill: a new source, subcommand or flag goes in `bin/search.py` and a line goes in the tables above.
- **Never break existing use:** don't rename or remove commands, flags or output fields, and don't change a default. New behavior goes behind a new flag or command. After a change, run `search`, `lookup` and `status` once to check nothing else broke.
- **Skill-specific extras** (custom scoring, a feed only one skill reads) live in that skill's own `bin/` and call this script for the shared parts.
- Keep it standard-library Python (`certifi` optional), read-only, pacing-aware and cached.

## Other ways in (outside this script)

- **Paper full text:** `oa <DOI>` for a free PDF; Europe PMC `oa_pdf` links; arXiv PDFs.
- **Local PDFs and notes:** your Zotero storage folder and your own paper notes (note their locations in `personal.md`).
- **Web pages with no API** (a lab page, a journal's author guide): WebSearch / WebFetch, as a last resort and never to get around a rate limit.
