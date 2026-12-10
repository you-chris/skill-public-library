---
name: cv-update
description: "Update the user's LaTeX CV and resume: add or update publications in refs.bib (from a description, DOI, PDF, or an OpenAlex check for papers not yet listed), add talks/honors/service/experience entries, regenerate the publication lists, and rebuild cv.pdf and resume.pdf. Stops for review before any commit. Needs a CV repo laid out as described below. Trigger: /cv-update, \"update my CV\", \"add this paper to my CV\", \"new paper accepted\", \"check for new papers\", \"my paper got published\"."
allowed-tools: Bash, Read, Write, Edit, Grep, Glob
created: 2026-09-27
updated: 2026-12-10
model: opus
---

# cv-update: keep the LaTeX CV and resume current

If `personal.md` exists in this skill's folder, read it first: it holds the user's values for the settings below. Otherwise ask the user for them once and offer to write them to `personal.md`.

| Setting | Meaning |
|---|---|
| CV repo | Folder of the git repo that holds the CV (here called `<repo>`); everything lives in its `CV/` folder |
| Name in `refs.bib` | How the user's own name is written, e.g. `Last, First` (here `<Last, First>`) |
| OpenAlex author ID / ORCID | Used to find papers missing from `refs.bib` |
| Page limits | Pages the CV and the resume must stay within (for example CV about 6, resume exactly 2); say "none" if there is no limit |

The website is handled separately by the `site-sync` skill; `/academic-update` runs both.

**What this skill assumes.** A LaTeX CV repo with `refs.bib` as the one source for publications, and the layout in the table below. The table describes one setup; with another layout, keep the workflow (collect, draft, edit, build, verify, review, commit) and map each row to your own files. Two helper scripts are optional and are not shipped here: `tools/pubs.py` (`build` writes the publication lists from `refs.bib`, `check` lists papers missing from it, `fetch DOI` drafts an entry) and the LaTeX class files. Without `pubs.py`, use the `research-sources` skill's `author` command for the missing-paper check, `doi.org` content negotiation or Crossref for drafting an entry, and edit the publication lists by hand.

## How the CV is wired (read before editing)

| File | Role | Edit? |
|---|---|---|
| `refs.bib` | **Single source of truth for publications** (CV, resume, website) | yes |
| `pubstyle.tex` | Auto-highlights the user's name + status labels; hides DOIs | rarely |
| `tools/pubs.py` | `build` / `check` / `fetch DOI` (stdlib only) | rarely |
| `cv/writing.tex`, `cv/writing_r.tex` | **Generated** by `pubs.py build` | never by hand |
| `cv/writing_r_extra.tex` | Hand-written resume blurb; uses `\numposters`, `\nummentored` | yes |
| `cv/presentation.tex` | Talks, interviews (`\cvhonor{type}{title}{venue}{date}`, newest first) | yes |
| `cv/honors.tex`, `cv/services.tex`, `cv/experience.tex`, `cv/education.tex`, `cv/summary_cv.tex` | Other CV sections | yes |
| `cv/*_r.tex` | Resume variants of the same sections | yes, keep in step |
| `cv.tex` → `cv.pdf`, `resume.tex` → `resume.pdf` | The two published documents (class, photo, name line, section list) | rarely |
| `preamble.tex` | Packages, fonts, colors shared by both | rarely |
| `contact.tex` | Phone, email, website, LinkedIn, Scholar, GitHub, shared by both | yes |
| `archive/` | Old or tailored variants (industry resume, cover letter); not maintained, don't build | no |

`refs.bib` conventions are documented in its header. The essentials:
- The user's name is always written the same way (`<Last, First>`, no markup; `pubstyle.tex` highlights it).
- Exactly one category keyword: `journal | conference | poster | mentored`; add `selected` to feature on the website home page.
- Unpublished work: no `year`; `pubstate = {inpreparation | submitted | inreview | forthcoming}`. When it's published, delete `pubstate` and add `year`, `month`, `doi`, `pages`/`volume`.
- Protect acronyms/proper nouns in titles with braces (`{AI}`, `{ALEX}`, `{Build-A-Being Yourself}`), because APA sentence-cases titles.
- Optional web/resume fields: `shorttitle`, `shortvenue`, `pdf` (file in the website's `samples/`), `pdfnote`, `doi` (bare, no https prefix).
- Ordering and numbering are automatic (newest first, unpublished last). Never edit counts by hand.

## Workflow

1. **Collect what changed.** From the user's message, and if they asked to check (or said "new papers" without details) run:
   ```bash
   cd <repo>/CV && PYTHONIOENCODING=utf-8 python tools/pubs.py check
   ```
   It queries OpenAlex (the author ID or ORCID from the settings) and prints papers missing from `refs.bib` and entries whose `pubstate` looks stale. (Without `pubs.py`: `python <research-sources folder>/bin/search.py author <ORCID or OpenAlex ID> --sort recent`, then compare the DOIs with `refs.bib` yourself.) **Show the list and ask which to add/update.** Never add a paper the user hasn't confirmed; OpenAlex sometimes lists preprints of existing papers or other people's work.
2. **Draft entries.** For a DOI: `python tools/pubs.py fetch <doi>` prints a draft; then fix it: the user's name as `<Last, First>`, sentence-case title with braces, proper venue name, category keyword, a descriptive key (`firstauthorYEARword`). For a PDF, read it for the metadata. Ask for anything you can't verify (venue, status). Don't guess.
3. **Edit** `refs.bib` (and other `cv/*.tex` sections for talks, honors, service, and so on). Match the surrounding formatting exactly. Put new `\cvhonor` entries in date order.
4. **Regenerate and build:**
   ```bash
   cd <repo>/CV && python tools/pubs.py build && latexmk -xelatex -interaction=nonstopmode -silent cv.tex resume.tex
   ```
   After a successful build, run `latexmk -c cv.tex resume.tex` to clear the aux/log files. The first build after MiKTeX updates can take ~3 minutes. On failure, read `cv.log`/`resume.log` (`grep -n '^!' cv.log`) and `cv.blg` for biber errors; fix and rebuild.
5. **Verify.** `pdfinfo cv.pdf | grep Pages` (against the page limits in the settings; if the resume grows past its limit, tighten `shorttitle`s or tell the user). Render the changed page(s) and look at them:
   `pdftoppm -png -r 80 -f N -l N cv.pdf <scratchpad>/cvpage` then Read the PNG. Confirm the user's name is highlighted and the numbering is right.
6. **Report and stop for review.** Show `git -C <repo> status --short` and `git diff --stat`, summarize what was added or changed, and ask before committing. On approval:
   ```bash
   cd <repo> && git add -A CV && git commit -m "CV: <what changed>" && git push
   ```
   (`cv.pdf` and `resume.pdf` are tracked on purpose; aux files are gitignored.)
7. If invoked by `/academic-update`, hand off to `site-sync` next (it copies `refs.bib` and the PDFs to the website).

## Guardrails
- Layout is flexible: sections can move between pages. Never add manual `\newpage`s; `cv.tex` keeps headings with their content (needspace). Keep the resume within its page limit.
- Don't change wording of existing entries, dates, or the header (phone, email) unless asked.
- Don't delete publications; if one is withdrawn, ask.
- If network calls fail (OpenAlex unreachable), say so and continue with what the user provided.
