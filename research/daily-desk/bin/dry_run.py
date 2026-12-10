"""Stage 1 dry run: fetch, dedupe, score, pick candidates, read full text for paper finalists.
Uses NO model tokens. Writes out/<date>/candidates.json and Candidates.html for review.

    python dry_run.py [--date 2026-10-22]
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime

import activity
import articles
import desk_io
import fetch_all
import fulltext
import score
import seen_index
from common import DATA, load_json_config, norm_title, norm_url

# Fetch a little wide, then enforce the real rules below: news and academy are from the run day (or the day before, if
# something important was missed). Papers are at most 14 days old, and the last few days get a score bonus.
DAYS = {"tech": 5, "academy": 3, "papers": 14}
NEWS_MAX_AGE = 2          # news: today and the last two days (older days score lower)
SLOW_SOURCES = ("simon willison", "hugging face", "latent space", "interconnects", "import ai", "ahead of ai")
SLOW_MAX_AGE = 5          # newsletters and blogs post weekly, so a 1-day window hid all of them
PAPER_MAX_AGE = 14
N = {"papers": 10, "tech": 14, "academy": 8}
FULLTEXT_TRY = 8
STATE = desk_io.OLD_STATE


def shown_sets():
    try:
        shown = json.loads(STATE.read_text(encoding="utf-8")).get("shown", {})
    except Exception:  # noqa: BLE001
        return set(), set()
    return {norm_url(u) for u in shown}, {norm_title(v.get("title", "")) for v in shown.values()}


def paper_from_feed(it):
    return {"title": it["title"], "authors": [], "venue": it["source"], "date": it["date"], "doi": "",
            "url": it["link"], "abstract": it["summary"], "pmcid": "", "oa": False, "src": "journal-feed",
            "srcs": ["journal-feed"], "projects": []}


def run(date):
    """Fetch, dedupe, score, pick, read full text. Writes out/<date>/ and returns everything for the caller."""
    out_dir = DATA / "out" / date
    (out_dir / "fulltext").mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    src = load_json_config("sources")
    queries = load_json_config("queries")["queries"]
    timings, health = {}, []

    def step(name, fn):
        t0 = time.time()
        r = fn()
        timings[name] = round(time.time() - t0, 1)
        print(f"  {name}: {timings[name]}s", flush=True)
        return r

    print("Fetching...", flush=True)
    tech, h = step("tech feeds", lambda: fetch_all.fetch_feeds(src["tech"], DAYS["tech"], "tech")); health += h
    acad, h = step("academy feeds", lambda: fetch_all.fetch_feeds(src["academy"], DAYS["academy"], "academy")); health += h
    jfeed, h = step("journal feeds", lambda: fetch_all.fetch_feeds(src["journals"], DAYS["papers"], "paper")); health += h
    api_papers, h = step("paper APIs", lambda: fetch_all.fetch_papers(queries, DAYS["papers"])); health += h

    papers, seen = [], set()
    for p in api_papers + [paper_from_feed(i) for i in jfeed]:
        k = norm_title(p["title"])
        if k and k not in seen:
            seen.add(k); papers.append(p)

    raw_counts = {"tech": len(tech), "academy": len(acad), "papers": len(papers)}
    shown_urls, shown_titles = desk_io.seen_keys(exclude_date=date)
    def fresh(it):
        return norm_url(it.get("link") or it.get("url")) not in shown_urls and norm_title(it["title"]) not in shown_titles
    tech, acad = [i for i in tech if fresh(i)], [i for i in acad if fresh(i)]

    run_day = datetime.strptime(date, "%Y-%m-%d").date()
    def age(it):
        try:
            return (run_day - datetime.strptime((it.get("date") or "")[:10], "%Y-%m-%d").date()).days
        except ValueError:
            return 99
    def slow(it):
        return any(k in (it.get("source") or "").lower() for k in SLOW_SOURCES)
    tech = [i for i in tech if age(i) <= (SLOW_MAX_AGE if slow(i) else NEWS_MAX_AGE)]
    # academy means institutions and policy, not research papers: drop anything that links to a paper database
    PAPER_LINK = re.compile(r"pmc\.ncbi|pubmed|ncbi\.nlm|doi\.org|arxiv\.org|biorxiv|medrxiv|sciencedirect|springer\.com/article|mdpi\.com|frontiersin|jmir\.org|researchgate", re.I)
    PAPER_TITLE = re.compile(r"(systematic review|meta-analysis|randomi[sz]ed|cohort|cross-sectional|scoping review|qualitative study|a pilot|protocol for)", re.I)
    acad = [i for i in acad if age(i) <= NEWS_MAX_AGE and not PAPER_LINK.search(i.get("link") or "") and not PAPER_TITLE.search(i["title"])
            and not re.search(r"\(\.gov\)", i.get("source") or "")]
    papers = [p for p in papers if age(p) <= PAPER_MAX_AGE]
    # never offer a paper twice: old brief index, the literature folder, and everything the desk has shown
    papers, already_seen = step("already-seen filter", lambda: seen_index.Seen().filter(papers))
    dedup_counts = {"tech": len(tech), "academy": len(acad), "papers": len(papers)}

    print("Scoring...", flush=True)
    profile = step("load profile + embeddings", score.load_profile)
    tech = step("score tech", lambda: score.score_items(tech, profile, "summary"))
    acad = step("score academy", lambda: score.score_items(acad, profile, "summary"))
    papers = step("score papers", lambda: score.score_items(papers, profile, "abstract"))
    REPOS = ("open science framework", "figshare", "zenodo", "escholarship", "osf preprints", "dataport", "kaggle", "mendeley data", "dryad", "ssrn electronic journal",
             "international journal of advanced", "research square")
    for p in papers:                       # newer is better: the last 2 days count most
        a = age(p)
        p["score"] = round(p["score"] + (0.10 if a <= 2 else 0.06 if a <= 5 else 0.03 if a <= 9 else 0.0), 3)
        # registrations, protocols and repository uploads have no findings to report
        if any(r in (p.get("venue") or "").lower() for r in REPOS):
            p["score"] = round(p["score"] - 0.25, 3)
        if re.search(r"\bprotocol\b|\bpre-?registration\b|\bstudy plan\b", p["title"], re.I):
            p["score"] = round(p["score"] - 0.20, 3)
    for it in tech + acad:                 # older news only surfaces if it is strong (blogs and newsletters are exempt)
        if age(it) >= 1 and not slow(it):
            it["score"] = round(max(0.0, it["score"] - 0.05 * min(age(it), 2)), 3)
    # items with only a headline cannot be summarized honestly, so they rank lower than items with real text
    for it in tech + acad:
        if len(it.get("summary") or "") < 100 and "news.google.com" in (it.get("link") or ""):
            it["score"] = round(max(0.0, it["score"] - 0.25), 3)
    # publisher quality prior and consumer-style titles (listicles, "I tested", how-tos)
    profile_cfg = load_json_config("profile")
    outlets = profile_cfg.get("outlets", {})
    junk = re.compile(profile_cfg.get("junk_title", "$^"), re.I)
    for it in tech + acad:
        src = (it.get("source") or "").lower()
        if any(k in src for k in outlets.get("weak", [])):
            it["score"] = round(max(0.0, it["score"] - 0.20), 3)
        elif any(k in src for k in outlets.get("good", [])):
            it["score"] = round(it["score"] + 0.10, 3)
        if junk.search(it["title"]):
            it["score"] = round(max(0.0, it["score"] - 0.25), 3)
    # academy: institutional and policy news gets a bonus. It does not need to touch a project.
    INST = re.compile(r"(nih|nsf|fda|hhs|arpa-h|congress|funding|grants?|indirect costs?|policy|policies|guidance|rule|regulat\w+|"
                      r"journal|publisher|peer review|retract\w+|research integrity|university|universities|medical school|business school|"
                      r"faculty|postdocs?|tenure|accreditation|enrollment|oversight|ethics|irb)", re.I)
    for it in acad:
        if INST.search(it["title"]):
            it["score"] = round(it["score"] + 0.12, 3)
    # papers: favor projects with recent activity, drop generic software-engineering agent papers
    act = activity.project_activity(date)
    GENERIC_SWE = re.compile(r"github|pull requests?|swe-bench|infrastructure as code|code generation|code review|software engineering|repositor", re.I)
    HEALTH_RES = re.compile(r"clinical|health|medical|patient|research|scientific|education|student|learning|institution|governance|safety", re.I)
    for p in papers:
        p["activity_bonus"] = act.get(p.get("affects") or "", {}).get("bonus", 0.0)
        p["score"] = round(p["score"] + p["activity_bonus"], 3)
        if GENERIC_SWE.search(p["title"] + " " + (p.get("abstract") or "")[:400]) and not HEALTH_RES.search(p["title"]):
            p["score"] = round(p["score"] - 0.15, 3)
    # the LLM-stack beat (architecture, inference, open weights, coding agents) is reserved 3 of the 10 tech slots
    ranked = sorted(tech, key=lambda x: x["score"], reverse=True)
    stack_build = [i for i in ranked if i["best_doc"].startswith("How large language models are built") and i["score"] >= 0.40]
    stack_use = [i for i in ranked if i["best_doc"].startswith("How people use coding agents") and i["score"] >= 0.40]
    base = score.pick(tech, N["tech"] - 4)
    extra = score.pick([i for i in stack_build if i not in base], 3)
    extra += score.pick([i for i in stack_use if i not in base and i not in extra], 4 - len(extra))
    picks = {"tech": base + extra, "academy": score.pick(acad, N["academy"]), "papers": score.pick_diverse(papers, N["papers"], max_per=2)}

    print("Reading full text for the top papers...", flush=True)
    ft_rows = []
    def read_all():
        for p in picks["papers"][:FULLTEXT_TRY]:
            r = fulltext.read_paper(p)
            slug = norm_title(p["title"])[:40].replace(" ", "-")
            (out_dir / "fulltext" / f"{slug}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            p["fulltext"] = {k: r[k] for k in ("route", "ok", "error", "chars", "est_tokens")} | {"headings": r["headings"][:12]}
            ft_rows.append({"title": p["title"], "venue": p["venue"], **p["fulltext"], "has_results": bool(r["results"]), "n_tables": len(r["tables"])})
    step("full text", read_all)
    step("article lead text", lambda: articles.enrich(picks["tech"] + picks["academy"]))

    # what stage 3 would send Claude: one compact line per candidate
    def payload_chars(it, field):
        return len(f"{it['title']} | {it.get('source') or it.get('venue')} | {it.get('date')} | {(it.get(field) or '')[:450]} | {it.get('affects')}")
    payload = sum(payload_chars(i, "abstract") for i in picks["papers"]) + sum(payload_chars(i, "summary") for k in ("tech", "academy") for i in picks[k])
    ft_ok = [r for r in ft_rows if r["ok"]][:3]
    stats = {"date": date, "secs_total": round(time.time() - t_start, 1), "timings": timings, "raw_counts": raw_counts,
             "after_dedup": dedup_counts, "picked": {k: len(v) for k, v in picks.items()},
             "stage3_candidate_payload_tokens_est": round(payload / 4),
             "fulltext_tokens_est_for_3_finalists": sum(r["est_tokens"] for r in ft_ok), "fulltext_ok": len(ft_ok),
             "activity": act, "already_seen": {"count": len(already_seen), "samples": already_seen[:25]},
             "model_tokens_used": 0}

    def strip(it):
        return {k: v for k, v in it.items() if k != "_v"}
    (out_dir / "candidates.json").write_text(json.dumps({"stats": stats, "health": health, "fulltext": ft_rows,
        "picks": {k: [strip(i) for i in v] for k, v in picks.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    from report import write_report
    write_report(out_dir / "Candidates.html", stats, health, ft_rows, picks)
    return {"stats": stats, "health": health, "ft_rows": ft_rows, "picks": picks, "out_dir": out_dir}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    r = run(ap.parse_args().date)
    print(json.dumps(r["stats"], indent=1))
    bad = [x for x in r["health"] if not x["ok"]]
    print(f"\nSources: {len(r['health']) - len(bad)} ok, {len(bad)} failed")
    print("Report:", r["out_dir"] / "Candidates.html")


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
