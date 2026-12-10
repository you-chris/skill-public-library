"""Stage 1a: fetch. Free, read-only, no model tokens.

- fetch_feeds(): RSS/Atom feeds, each isolated so one failure never stops the run
- fetch_papers(): Europe PMC, OpenAlex and arXiv via the research-sources skill, date-bounded, merged by DOI or title
"""
import json
import re
import subprocess  # noqa: S404 - runs the research-sources script
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from common import http, norm_title, parse_date, parse_feed, RESEARCH_SOURCES

KEYWORDS = ["ai", "a.i.", "artificial intelligence", "agent", "agentic", "llm", "large language model", "chatbot",
            "gpt", "claude", "gemini", "transformer", "inference", "open-weight", "fine-tuning", "rag", "mcp",
            "machine learning", "model", "digital health", "vaccine", "vaccination", "telehealth", "clinical trial",
            "funding", "grant", "peer review", "policy", "regulation", "oversight", "wearable", "virtual reality"]


def _matches(item):
    hay = f"{item['title']} {item['summary']}".lower()
    return any(re.search(rf"\b{re.escape(k)}s?\b", hay) for k in KEYWORDS)


def _one_feed(feed, cutoff):
    t0 = time.time()
    try:
        items = parse_feed(http(feed["url"], timeout=20, retries=1))
    except Exception as exc:  # noqa: BLE001
        return feed, [], {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160], "secs": round(time.time() - t0, 1)}
    kept, raw = [], len(items)
    for it in items:
        if feed.get("max_items") and len(kept) >= feed["max_items"]:
            break
        source = feed["source"]
        title = it["title"]
        if "news.google.com" in feed["url"] and " - " in title:
            title, pub = title.rsplit(" - ", 1)
            source = f"{pub.strip()} (via Google News)"
        dt = parse_date(it["published"])
        if dt is not None and dt < cutoff:
            continue
        it = {**it, "title": title.strip(), "source": source, "date": dt.date().isoformat() if dt else "",
              "paywalled": bool(feed.get("paywalled")) or title.startswith("STAT+:")}
        if feed.get("link_contains") and feed["link_contains"] not in (it.get("link") or ""):
            continue
        if feed.get("filter", True) and not _matches(it):
            continue
        kept.append(it)
    return feed, kept, {"ok": True, "raw": raw, "kept": len(kept), "secs": round(time.time() - t0, 1)}


def fetch_feeds(feeds, days, kind):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda f: _one_feed(f, cutoff), feeds))
    items, health, seen = [], [], set()
    for feed, kept, h in results:
        health.append({"kind": kind, "source": feed["source"], "url": feed["url"], **h})
        for it in kept:
            key = norm_title(it["title"])
            if key in seen:
                continue
            seen.add(key)
            items.append({**it, "kind": kind})
    return items, health


# ---------------------------------------------------------------- papers

# Europe PMC and OpenAlex come from the shared research-sources skill (one place for paper search,
# pacing and keys). Its --full records carry the dates and ids the desk needs.


def _research_sources(source, q, days, extra=()):
    proc = subprocess.run([sys.executable, RESEARCH_SOURCES, "search", q, "--sources", source, "--days", str(days),  # noqa: S603
                           "--full", "--limit", "25", *extra], capture_output=True, text=True, encoding="utf-8", timeout=180, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"research-sources exited {proc.returncode}: {proc.stderr.strip()[-200:]}")
    data = json.loads(proc.stdout)
    if data["failed_sources"]:
        raise RuntimeError(data["failed_sources"][0]["error"])
    out = []
    for r in data["results"]:
        doi = r.get("doi") or ""
        out.append({
            "title": r["title"], "authors": r["authors"][:12], "venue": r.get("venue") or "", "date": r.get("date") or "",
            "doi": doi, "url": (f"https://doi.org/{doi}" if doi else r.get("url") or ""), "abstract": (r.get("abstract") or "")[:2200],
            "pmcid": r.get("pmcid") or "", "pmid": r.get("pmid") or "",
            "oa": bool(r.get("is_oa") or r.get("oa_pdf")), "oa_url": r.get("oa_pdf") or "", "src": source})
        if source == "arxiv":
            out[-1].update(venue="arXiv", url=r.get("url") or out[-1]["url"], arxiv_id=r.get("arxiv_id") or "", oa=True)
    return out


def _epmc(q, days):
    return _research_sources("europepmc", q, days)


def _openalex(q, days):
    return _research_sources("openalex", q, days)


def _arxiv(q, days):
    # Desk queries use arXiv syntax (cat:cs.AI AND ...), so pass them through as raw; newest first.
    return _research_sources("arxiv", "raw:" + q, days, extra=("--sort", "recent"))


def fetch_papers(queries, days):
    health = []
    epmc_jobs = [("europepmc", qd, qd["q"]) for qd in queries]
    openalex_jobs = [("openalex", qd, qd["q"]) for qd in queries]
    arxiv_jobs = [("arxiv", qd, qd["arxiv"]) for qd in queries if qd.get("arxiv")]
    fns = {"europepmc": _epmc, "openalex": _openalex, "arxiv": _arxiv}
    found = []

    def run(job):
        name, qd, q = job
        t0 = time.time()
        try:
            res = fns[name](q, qd.get("days", days))
            return job, res, {"ok": True, "kept": len(res), "secs": round(time.time() - t0, 1)}
        except Exception as exc:  # noqa: BLE001
            return job, [], {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160], "secs": round(time.time() - t0, 1)}

    def run_arxiv_serial():
        outs = []
        for j in arxiv_jobs:           # arXiv asks for one request every ~3 seconds
            outs.append(run(j))
            time.sleep(3.1)
        return outs

    def run_openalex_serial():
        outs = []
        for j in openalex_jobs:        # parallel calls trip OpenAlex's rate limit, so one at a time
            outs.append(run(j))
            time.sleep(0.7)
        return outs

    def run_epmc_serial():
        # twelve parallel calls got HTTP 503 from Europe PMC on 2026-10-27, so go one at a time.
        # If every query still fails, the service is down: wait once and run the whole set again.
        for attempt in range(2):
            outs = []
            for j in epmc_jobs:
                outs.append(run(j))
                time.sleep(0.6)
            if any(h["ok"] for _, _, h in outs):
                return outs
            time.sleep(30)
        return outs

    with ThreadPoolExecutor(max_workers=3) as pool:
        ax = pool.submit(run_arxiv_serial)
        oa = pool.submit(run_openalex_serial)
        ep = pool.submit(run_epmc_serial)
        outs = ep.result() + ax.result() + oa.result()
    for (name, qd, q), res, h in outs:
        health.append({"kind": "paper-api", "source": f"{name}: {q[:48]}", "project": qd["project"], **h})
        for r in res:
            found.append({**r, "query_project": qd["project"]})

    merged, by_key = [], {}
    for r in found:
        if not r["title"]:
            continue
        key = r["doi"] or norm_title(r["title"])
        key2 = norm_title(r["title"])
        hit = by_key.get(key) or by_key.get(key2)
        if hit is None:
            r = {**r, "srcs": [r["src"]], "projects": [r["query_project"]]}
            merged.append(r)
            by_key[key] = by_key[key2] = r
        else:
            hit["srcs"] = sorted(set(hit["srcs"]) | {r["src"]})
            hit["projects"] = sorted(set(hit["projects"]) | {r["query_project"]})
            for f in ("abstract", "pmcid", "oa_url", "arxiv_id", "venue", "date"):
                if not hit.get(f) and r.get(f):
                    hit[f] = r[f]
            hit["oa"] = hit.get("oa") or r.get("oa")
    return merged, health
