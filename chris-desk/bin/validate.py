"""Checks content.json against the rules in WRITING.md before anything is rendered. Returns (errors, warnings)."""
import re

import chartlib

KINDS = ("papers", "tech", "acad")
PAPER_FIELDS = ["Type", "Sample", "Setting", "Compared", "Follow-up", "Affects"]
NEWS_FIELDS = ["Event", "Who", "Key fact", "Confidence", "Affects"]
TEXT_KEYS = ("title", "takeaway", "summary", "for_you", "why", "byline")


def _texts(it):
    for k in TEXT_KEYS:
        if it.get(k):
            yield k, it[k]
    for sec in it.get("details", []):
        for i, p in enumerate(sec.get("paras", [])):
            yield f"details[{sec.get('h')}].{i}", p
    if it.get("chart"):
        yield "chart.caption", it["chart"].get("caption", "")
        yield "chart.label", it["chart"].get("label", "")


def check(content):
    errs, warns = [], []
    items = content.get("items", [])
    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids):
        errs.append("duplicate item ids")
    if not re.match(r"\d{4}-\d{2}-\d{2}$", content.get("date", "")):
        errs.append("date must be YYYY-MM-DD")
    counts = {k: sum(1 for i in items if i.get("kind") == k) for k in KINDS}
    if len(items) > 10:
        warns.append(f"{len(items)} items. The cap is about 10, unless something is a must-see")
    if counts["papers"] > 3:
        warns.append(f"{counts['papers']} papers. The target is 2 to 3")
    for it in items:
        tag = f"[{it.get('id')}]"
        for k in ("id", "kind", "top", "title", "url", "takeaway", "summary", "for_you", "glance", "details", "why", "source_label", "source_url", "tags"):
            if not it.get(k):
                errs.append(f"{tag} missing {k}")
        if it.get("kind") not in KINDS:
            errs.append(f"{tag} kind must be one of {KINDS}")
            continue
        if not (it.get("url", "").startswith("http") and it.get("source_url", "").startswith("http")):
            errs.append(f"{tag} urls must start with http")
        # glance: same fields for every item of a kind, Affects always last
        labels = [g[0] for g in it.get("glance", [])]
        want = PAPER_FIELDS if it["kind"] == "papers" else NEWS_FIELDS
        if labels != want:
            errs.append(f"{tag} glance fields must be exactly {want}, got {labels}")
        # style: no em dashes, no semicolons, short takeaway, paragraph size
        for key, text in _texts(it):
            if "—" in text or "–" in text.replace("0–", ""):
                errs.append(f"{tag} {key}: dash used. No em or en dashes")
            if ";" in text:
                errs.append(f"{tag} {key}: semicolon. Split the sentence")
            if re.search(r"\b(e\.g\.|i\.e\.|etc\.)", text):
                errs.append(f"{tag} {key}: e.g., i.e. or etc. Write it out")
        words = len(it.get("takeaway", "").split())
        if words > 24:
            warns.append(f"{tag} takeaway is {words} words. Aim for 20 or fewer")
        sents = [s for s in re.split(r"(?<=[.?!])\s+", it.get("summary", "")) if s]
        lo = 2 if it.get("thin") else 3
        if not lo <= len(sents) <= 6:
            warns.append(f"{tag} summary has {len(sents)} sentences. Aim for {'2' if it.get('thin') else '4 to 6'}")
        for s in sents:
            if len(s.split()) > 32:
                warns.append(f"{tag} a summary sentence has {len(s.split())} words")
        if it["kind"] == "papers" and it.get("image"):
            errs.append(f"{tag} papers never get an image")
        if it.get("chart"):
            if it["kind"] != "papers":
                warns.append(f"{tag} chart on a non-paper")
            for e in chartlib.validate(it["chart"].get("spec", {})):
                errs.append(f"{tag} chart: {e}")
            for k in ("label", "caption"):
                if not it["chart"].get(k):
                    errs.append(f"{tag} chart needs a {k}")
    # brief
    brief = content.get("brief", {})
    for k in KINDS:
        if counts[k] and k not in brief:
            errs.append(f"brief missing the {k} column")
        for li in brief.get(k, {}).get("items", []):
            if f"{li.get('go')}" not in ids:
                errs.append(f"brief item points at unknown id {li.get('go')!r}")
            for key in ("head", "line"):
                t = li.get(key, "")
                if not t or "—" in t or ";" in t:
                    errs.append(f"brief {k}: bad {key}")
    return errs, warns
