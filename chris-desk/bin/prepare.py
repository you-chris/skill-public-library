"""Stage 2a: run the free pipeline, then write ONE compact input file for Claude: work/<date>/brief_input.json.

    python prepare.py [--date YYYY-MM-DD]

Claude reads brief_input.json plus WRITING.md, picks and writes, and saves work/<date>/content.json.
Then `python build.py --date YYYY-MM-DD` validates it, fetches images, and renders the page.
"""
import argparse
import json
import re
import sys
from datetime import datetime

import dry_run
import score
from common import DATA

FT_FINALISTS = 3


def project_notes():
    """One short line per project so 'For you' lines can be specific and accurate."""
    notes = {}
    for d in score.load_profile()["docs"]:
        if d["kind"] == "project":
            notes[d["label"]] = d["text"][:420]
    return notes


def cand(it, kind, idx):
    base = {"id": f"{kind[0]}{idx}", "title": it["title"], "source": it.get("source") or it.get("venue") or "",
            "date": it.get("date", ""), "url": it.get("link") or it.get("url") or "", "affects": it.get("affects", ""),
            "score": it["score"], "paywalled": bool(it.get("paywalled"))}
    if kind == "papers":
        base.update({"authors": it.get("authors", [])[:10], "venue": it.get("venue", ""), "doi": it.get("doi", ""),
                     "open_access": bool(it.get("oa")), "abstract": (it.get("abstract") or "")[:2000]})
        base.pop("source")
    else:
        # the publisher's own lead text when we could fetch it, otherwise the feed excerpt (often just the headline)
        lead = it.get("lead") or ""
        base["text"] = lead if len(lead) > len(it.get("summary") or "") else (it.get("summary") or "")[:450]
        base["text_source"] = "publisher page" if lead else "feed excerpt only"
        base["headline_only"] = len(base["text"]) < 120
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    date = ap.parse_args().date
    r = dry_run.run(date)
    picks, out_dir = r["picks"], r["out_dir"]
    work = DATA / "work" / date
    work.mkdir(parents=True, exist_ok=True)

    papers = [cand(p, "papers", i + 1) for i, p in enumerate(picks["papers"])]
    # attach the extracted full text for the first few finalists that read successfully
    attached = 0
    for p_raw, p in zip(picks["papers"], papers):
        ft = p_raw.get("fulltext")
        if ft and ft["ok"] and attached < FT_FINALISTS:
            slug = re.sub(r"\s+", "-", re.sub(r"[^a-z0-9]+", " ", p_raw["title"].lower()).strip())[:40]
            data = json.loads((out_dir / "fulltext" / f"{slug}.json").read_text(encoding="utf-8"))
            p["full_text"] = {"route": data["route"], "methods": data["methods"], "results": data["results"], "tables": data["tables"]}
            attached += 1
    data = {
        "date": date,
        "weekday": datetime.strptime(date, "%Y-%m-%d").strftime("%A"),
        "targets": {"papers": "2 to 3", "tech": 3, "academy": 2, "max_total": 10},
        "projects": project_notes(),
        "project_activity": {k: v["sessions"] for k, v in r["stats"]["activity"].items()},
        "candidates": {"papers": papers,
                       "tech": [cand(i, "tech", n + 1) for n, i in enumerate(picks["tech"])],
                       "academy": [cand(i, "academy", n + 1) for n, i in enumerate(picks["academy"])]},
        "pipeline": {"secs": r["stats"]["secs_total"], "sources_failed": [h["source"] for h in r["health"] if not h["ok"]]},
    }
    fail_rate = len(data["pipeline"]["sources_failed"]) / max(1, len(r["health"]))
    data["pipeline"]["fail_rate"] = round(fail_rate, 2)
    # a quiet day is allowed to be quiet: with strict recency, few or no candidates is normal. Only a failed fetch is degraded.
    data["pipeline"]["degraded"] = fail_rate > 0.30
    # a whole class of paper source down (Europe PMC outage on 10/27 hid every medical journal) is not a quiet day
    down = sorted({h["source"].split(":")[0] for h in r["health"] if h["kind"] == "paper-api"} -
                  {h["source"].split(":")[0] for h in r["health"] if h["kind"] == "paper-api" and h["ok"]})
    data["pipeline"]["paper_sources_down"] = down
    data["pipeline"]["already_seen_dropped"] = r["stats"]["already_seen"]["count"]
    data["pipeline"]["recency_rules"] = "news and academy: today or yesterday only. papers: 14 days at most, newest scored higher."
    if down:
        print(f"\nWARNING: paper sources fully down: {down}. Medical-journal papers will be missing.")
    if data["pipeline"]["degraded"]:
        print(f"\nWARNING: degraded run. {fail_rate:.0%} of sources failed. Re-run prepare.py before writing anything.")
    (work / "brief_input.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    size = (work / "brief_input.json").stat().st_size
    print(f"\nWrote {work / 'brief_input.json'}  ({size:,} bytes, about {size // 4:,} tokens)")
    print(f"Papers with full text attached: {attached}")


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
