"""Stage 1c: full-text read for the paper finalists. Free, no model tokens.

Pulls only what Claude needs to write and chart a paper: Methods, Results and the tables.
Open-access routes only: Europe PMC XML (PMC) and arXiv HTML. A paper with neither falls back
to its abstract. (No PDF reader is installed, so PDF-only papers also fall back.)
"""
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

import urllib.parse

from common import http, http_json

CAPS = {"methods": 3500, "results": 7000, "tables": 4000}
METHODS_RE = re.compile(r"method|design|participants|procedure|study population|materials", re.I)
RESULTS_RE = re.compile(r"result|finding|outcome|experiment|evaluat|empirical|analysis|ablation", re.I)


def _cap(s, n):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " [cut]"


def _result(route, ok, **kw):
    r = {"route": route, "ok": ok, "headings": [], "methods": "", "results": "", "tables": [], "error": ""}
    r.update(kw)
    r["chars"] = {"methods": len(r["methods"]), "results": len(r["results"]), "tables": sum(len(t) for t in r["tables"])}
    r["est_tokens"] = round(sum(r["chars"].values()) / 4)
    return r


def _pack_tables(tables):
    out, used = [], 0
    for t in tables:
        if used + len(t) > CAPS["tables"]:
            break
        out.append(t); used += len(t)
    return out


def europepmc(pmcid):
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
    try:
        root = ET.fromstring(http(url, timeout=30, retries=0))  # noqa: S314 - Python's expat (>= 2.4.1) blocks entity-expansion attacks; no external entities
    except Exception as exc:  # noqa: BLE001
        return _result("europepmc-xml", False, error=f"{type(exc).__name__}: {exc}"[:140])
    body = root.find(".//body")
    if body is None:
        return _result("europepmc-xml", False, error="no body in XML")
    heads, methods, results = [], [], []
    for sec in body.findall("./sec"):
        title = (sec.findtext("title") or "").strip()
        heads.append(title)
        text = " ".join("".join(p.itertext()) for p in sec.iter("p"))
        if RESULTS_RE.search(title):
            results.append(text)
        elif METHODS_RE.search(title):
            methods.append(text)
    tables = []
    for tw in root.iter("table-wrap"):
        label = (tw.findtext("label") or "").strip()
        cap = " ".join("".join(c.itertext()) for c in tw.findall("./caption"))
        rows = []
        for tr in tw.iter("tr"):
            cells = ["".join(td.itertext()).strip() for td in tr if td.tag in ("td", "th")]
            if any(cells):
                rows.append(" | ".join(cells))
        tables.append(_cap(f"{label} {cap}", 200) + "\n" + "\n".join(rows))
    return _result("europepmc-xml", True, headings=heads, methods=_cap(" ".join(methods), CAPS["methods"]),
                   results=_cap(" ".join(results), CAPS["results"]), tables=_pack_tables(tables))


def arxiv_html(arxiv_id):
    url = f"https://arxiv.org/html/{arxiv_id}"
    try:
        soup = BeautifulSoup(http(url, timeout=30, retries=0), "lxml")
    except Exception as exc:  # noqa: BLE001
        return _result("arxiv-html", False, error=f"{type(exc).__name__}: {exc}"[:140])
    heads, methods, results = [], [], []
    for sec in soup.select("section.ltx_section"):
        t = sec.find(["h2", "h3"], class_=re.compile("ltx_title"))
        title = t.get_text(" ", strip=True) if t else ""
        heads.append(title)
        text = " ".join(p.get_text(" ", strip=True) for p in sec.select("p.ltx_p"))
        if RESULTS_RE.search(title):
            results.append(text)
        elif METHODS_RE.search(title):
            methods.append(text)
    tables = []
    for fig in soup.select("figure.ltx_table"):
        cap = fig.find("figcaption")
        rows = []
        for tr in fig.select("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if any(cells):
                rows.append(" | ".join(cells))
        tables.append(_cap(cap.get_text(" ", strip=True) if cap else "", 200) + "\n" + "\n".join(rows))
    if not heads:
        return _result("arxiv-html", False, error="page has no ltx sections (HTML version may not exist)")
    return _result("arxiv-html", True, headings=heads, methods=_cap(" ".join(methods), CAPS["methods"]),
                   results=_cap(" ".join(results), CAPS["results"]), tables=_pack_tables(tables))


def lookup_pmcid(doi):
    """Europe PMC knows which DOIs have an open full text in PMC."""
    try:
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
            {"query": f'DOI:"{doi}"', "format": "json", "resultType": "lite"})
        res = http_json(url).get("resultList", {}).get("result", [])
        return (res[0].get("pmcid") or "") if res else ""
    except Exception:  # noqa: BLE001
        return ""


def read_paper(paper):
    """Try the routes this paper offers, in order. Returns the first that works, else the last failure."""
    tried = []
    doi = (paper.get("doi") or "").lower()
    arxiv_id = paper.get("arxiv_id") or (doi.split("arxiv.", 1)[1] if "10.48550/arxiv." in doi else "")
    pmcid = paper.get("pmcid") or (lookup_pmcid(doi) if doi and not arxiv_id else "")
    if pmcid:
        tried.append(europepmc(pmcid))
        if tried[-1]["ok"]:
            return tried[-1]
    if arxiv_id:
        tried.append(arxiv_html(arxiv_id))
        if tried[-1]["ok"]:
            return tried[-1]
    if tried:
        return tried[-1]
    return _result("none", False, error="no open-access full-text route (no PMCID or arXiv id)")
