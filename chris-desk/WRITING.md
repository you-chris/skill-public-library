# Writing the desk (instructions for Claude)

You are the one model step in the pipeline. Python has already fetched, deduped, scored and read full text. You pick the items and write them as structured data. Python validates and renders.

```
python prepare.py --date YYYY-MM-DD     # free: writes work/<date>/brief_input.json
(you)  read brief_input.json, write work/<date>/content.json
python build.py --date YYYY-MM-DD       # validates, fetches images, renders, updates archive.js and days.js
```

**First check `pipeline.degraded` in `brief_input.json`.** If it is true, the fetch was badly incomplete (network trouble). Run `prepare.py` once more. If it is still degraded, stop and report that in one line. Never write a brief from a degraded run.

Fix every ERROR that `build.py` prints, then run it again. Do not open the rendered page to check it. Do not read anything except `brief_input.json`.

## 0. Recency and "already seen" (Python enforces these before you see anything)
- News and academy items are from the run day. Yesterday's items appear only if they scored high enough to matter.
- Papers are at most 14 days old, and the last two days score highest.
- Anything already in the reader's library (the configured literature folder), an older brief index, or an earlier desk page has been removed. `pipeline.already_seen_dropped` says how many.
- A quiet day is fine. If few candidates remain, write fewer items. Do not pad with older or weaker ones. If nothing in a section clears the bar, skip that section.

## 1. Pick
Candidates arrive already ranked. `project_activity` shows how many session logs mentioned each project in the last 10 days (all zero when no session logs are configured), and paper scores already include a bonus for busy projects. **Pick papers in this order:** (1) the most active projects (high `project_activity`, then the rest of `projects`), (2) a result with real numbers over a framework or position paper, (3) a paper with `full_text`. Do not take more than one generic coding-agent or software-engineering paper unless it bears directly on a project. If `pipeline.paper_sources_down` is not empty, say so in one line in your report.

**News bar (tech).** The old brief worked because it read like a serious newsroom. Pick reporting with a new fact, a number, a named decision, or a technical mechanism. Skip: product roundups and "I tested X" pieces, listicles and how-tos, funding or stock-market horse races, press releases, and consumer explainers. Prefer STAT, MIT Technology Review, Ars, Wired features, the Guardian, WSJ and NYT, KFF, Healthcare Dive, and the technical blogs and newsletters (Simon Willison, Latent Space, Interconnects, Import AI). Opinion is welcome when the author has a specific argument.

**Academy means the institutional and academic world, not papers.** Good: NIH, NSF or FDA policy and funding changes, journal and publisher rules (AI use, peer review, retractions), university and business-school AI policy, research-integrity cases, postdoc and faculty career news, accreditation and funder calls. **Never** pick a research paper, a study finding, a PubMed or PMC article, or a review. If a candidate is a study, skip it. An academy item does NOT need to affect a project: write `Affects` as "General" or "Academia" and write `why` about what the reader should know at the big-picture level (who is affected, what changes, when).
- Targets: 2 to 3 papers, 3 tech, 2 academy. Quality over count. Skip a section if nothing in it is good. More than 10 items only for a true must-see.
- **Must-see:** a paper or story that bears directly on active work (a project in `projects`). Mark it `"flag": "Active work"`. At most one per day.
- Tech: at least one item about how LLMs are built, served or used (architecture, inference, open weights, agents tooling), if one clears the bar. Otherwise skip it.
- Pick across projects and topics. Do not take two items that cover the same story.
- Papers: prefer candidates that have `full_text`. Use only what the abstract or full text says. Never fill a gap from memory.
- Academy: journals, institutions, funders, policy bodies, research-culture news. A funding notice needs its deadline from the source.
- News candidates carry `text` (the publisher's lead paragraphs) and `headline_only`. A `headline_only` item has nothing to summarize. Do not pick it unless nothing else fits. If you do, set `"thin": true` on the item, write 2 sentences from the headline only, set Confidence to "Headline only", and say so in `summary`. Never fill the gap from memory.
- Do not call something unread just because it is not in the reader's library. Do not assume what they have or have not read.

## 2. Write each item
Fields (all required unless marked optional):
```
id            short slug, no spaces ("hpv", "oe")
kind          "papers" | "tech" | "acad"
top           {left: "arXiv · Randomized trial", date: "Oct 22", flag: optional "Active work"}
title         the real title of the paper or article
url           link to the paper or article
byline        authors (up to ~9, then "et al.") for papers, outlet for news
takeaway      ONE plain sentence, 20 words or fewer. The finding, not the topic.
summary       one paragraph, 4 to 6 short sentences. What was done, the key numbers, the main caveat.
for_you       one sentence. Name the project and the reason. Use only facts in `projects`.
glance        see section 3
chart         optional, see section 4
details       [{h, paras:[...]}]: papers "What they did", "What they found". News "What happened".
why           2 to 3 sentences for "Why it matters to you". Specific to a project.
chips         ["Example project", "vaccine uptake"]. Project names first.
projects      the project names used in chips
tags          2 to 4 short lowercase tags, reused across days ("clinical-ai", "vaccine-uptake")
source_label  short ("arXiv", "Ars Technica")
source_url    same link, or the best primary source
source_long   optional longer label for the details footer
image         "auto" for tech and academy items whose page has a real photo. Never for papers.
```

## 3. At a glance (fixed fields)
- Papers, exactly six, in this order: `Type, Sample, Setting, Compared, Follow-up, Affects`.
- News and academy, exactly five: `Event, Who, Key fact, Confidence, Affects`.
- `Affects` is always last. Values are short (under 30 characters). Use the project name.
- `Confidence` says how solid the claim is: "3 outlets", "Self-reported, unaudited", "Company announcement", "Unchecked listing", "Court record".

## 4. Result chart (papers only, when the main result has numbers)
`chart: {spec, label, caption}`. The chart draws in a fixed slot. Types and the numbers each needs:

| type | rows need | use for |
|---|---|---|
| dot_ci | label, est, lo, hi, stars? | effect sizes with intervals (d, mean difference) |
| ratio | label, est, lo, hi, stars? | odds, hazard, risk ratios (log scale, line at 1) |
| lollipop | label, value, stars? | effect sizes with no interval reported |
| bars | label, value, plus `unit` | rates, accuracy, counts. Optional `bracket {a, b, stars}` |
| before_after | label, before, after, stars? | change per group |
| box | label, min, q1, med, q3, max | only when the paper reports quartiles |
| ranked | label, value | benchmark scores, best first |

Rules:
- Draw only numbers the paper reports. Never estimate from a figure. If the numbers are not there, omit the chart.
- Maximum 5 rows. Labels 26 characters or fewer. For more groups, show the 5 that matter and say "5 of N shown" in the caption.
- `stars` are the paper's own p-values: `*` p<.05, `**` p<.01, `***` p<.001, `ns` not significant. Never invent a p-value.
- A dot is filled when the interval excludes 0 (or 1 for ratios). That is arithmetic from the paper's numbers. Say so in the caption.
- The caption names the test a p-value belongs to ("time-by-group interaction"). "Not significant" never means "no effect".
- Effect size is the main visual. Significance is a mark on it.
- `label` starts "Main result:". Add `"color": "sun"` on one row to highlight a comparison arm.

## 5. Style: plain technical English, about 40% STE
Simplified Technical English (ASD-STE100) blended with plain professional prose.
- One idea per sentence. Average 15 words. Never more than 25.
- Active voice. Name who does the action.
- Concrete: a number, a name, an action. Not "improves outcomes".
- Define a technical term once, in parentheses: "motivational interviewing (MI, a counseling method that helps people state their own reasons to change)".
- One name per thing. No noun stacks over three words.
- **No em dashes. No en dashes. No semicolons. No "e.g.", "i.e." or "etc."** The validator rejects them.
- Keep some connecting words so it does not read like a manual. Vary sentence length.
- No AI tells: no empty openers, no "not X, it's Y", no "game-changer", no hype.
- Gender-neutral wording.

## 6. Honesty
- Say what you read. "I read only the abstract." "I have not read the JAMA paper."
- Paywalled source: write only from the excerpt and say so.
- A company's own numbers are "self-reported, unaudited" until someone else checks them.
- State caveats directly, without a "quick flag" lead-in.

## 7. Top brief box (`brief`)
```
brief: {
  papers:  {items: [{go: "<item id>", head: "<=7 words", line: "<=16 words"}], net: "one line, only if the papers agree"},
  tech:    {items: [...]},
  acad:    {items: [{go, head, line, tag: "Cite when writing oversight"}]}
}
```
One entry per item. `tag` (academy only) is an action: "Cite when ...", "Later, due Jun 2028".

## 8. File shape
```
{ "date": "YYYY-MM-DD", "meta": {"scanned": <total candidates seen>}, "items": [ ... ], "brief": { ... } }
```
Save it as `work/<date>/content.json`.

## Worked example (a paper)
```
{"id":"hpv","kind":"papers","flag":null,
 "top":{"left":"arXiv · Randomized trial","date":"Oct 22","flag":"Active work"},
 "title":"Large Language Model Chatbot Conversations vs Public Health Materials and Parental HPV Vaccination Intentions",
 "takeaway":"A chatbot did not beat plain health materials for parents' HPV vaccine intent",
 "glance":[["Type","Randomized trial"],["Sample","1,297 parents"],["Setting","US, Canada, UK"],["Compared","2 chatbots vs materials vs none"],["Follow-up","15 and 45 days"],["Affects","Pediatrics"]],
 "chart":{"label":"Main result: intent right after exposure","caption":"Effect size d versus no message, 95% confidence intervals. ...",
  "spec":{"type":"dot_ci","rows":[{"label":"Health materials","est":0.53,"lo":0.36,"hi":0.70,"color":"sun"},{"label":"Chatbot, default style","est":0.48,"lo":0.30,"hi":0.65}]}}}
```
