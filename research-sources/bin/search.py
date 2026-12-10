#!/usr/bin/env python
"""research-sources: read-only scholarly search for Claude skills.

`search`  papers: OpenAlex, Semantic Scholar, Crossref, Europe PMC
          (PubMed + PMC + preprints), arXiv, PubMed (NCBI E-utilities),
          IEEE Xplore (needs IEEE_API_KEY), and optionally Zotero (the local
          library; Zotero must be open). Merged by DOI/title and ranked by
          reciprocal-rank fusion. Opt-in extras (by name or --sources wide):
          ERIC, OSF preprints, CORE (needs CORE_API_KEY) and Scopus (needs
          SCOPUS_API_KEY and your institution's network or VPN).
`chase`   citation chasing through OpenAlex (refs and cited-by).
`trials`  ClinicalTrials.gov v2.
`grants`  NIH RePORTER (funded projects).
`oa`      Unpaywall: free full-text links for a DOI (needs RESEARCH_EMAIL).
`status`  which keys are set (values never printed).

Keys load from ../.env (see .env.example). Each source fails on its own and
is listed in "failed_sources" or "skipped_sources". Never writes anything.
DBLP and Google Scholar are not queried (bot check / no API).

Usage:
    python search.py search "alert fatigue" [--limit 15] [--since 2018] [--sources default|all|openalex,s2,...]
    python search.py chase 10.1145/3544548.3581503 [--direction both|refs|cited-by] [--limit 20]
    python search.py trials "MMR vaccine hesitancy" [--limit 10] [--status RECRUITING]
    python search.py grants "vaccine hesitancy chatbot" [--limit 10] [--since 2020]
    python search.py oa 10.1001/jama.2023.1234
    python search.py status
"""
import argparse
import contextlib
import hashlib
import threading
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor


def _load_env():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for line in lines:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip() and not os.environ.get(k.strip()):
                    os.environ[k.strip()] = v.strip()


_load_env()
EMAIL = os.environ.get("RESEARCH_EMAIL", "")
UA = "research-sources/1.0 (read-only research assistant" + (f"; mailto:{EMAIL}" if EMAIL else "") + ")"
ABSTRACT_CHARS = 400
DEFAULT_SOURCES = ["openalex", "s2", "crossref", "europepmc", "arxiv", "pubmed", "ieee"]
ALL_SOURCES = DEFAULT_SOURCES + ["zotero"]
EXTRA_SOURCES = ["eric", "osf", "core", "scopus"]  # opt-in: by name, or --sources wide


# Windows Python's default store misses some intermediate certs;
# certifi's bundle has them, so use it when installed.
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()


CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache")
CACHE_TTL = 7 * 24 * 3600  # responses reused for a week
FRESH_TTL = 6 * 3600       # newest-first and --days searches: new papers appear daily
NO_CACHE = False           # set by --no-cache
SORT = "relevance"         # set by search --sort (relevance | recent)
DAYS = None                # set by search --days: only items from the last N days
FULL = False               # set by search --full: exact date, ids, all authors, long abstracts

# Per-host pacing: minimum seconds between requests, from each API's published limits
# (see the Sources table in SKILL.md). The last-call time lives in a file under cache/pace/,
# so separate runs of this script (a routine and a chat session at once) share one pace.
_KEYED_NCBI = bool(os.environ.get("NCBI_API_KEY"))
_PACE = {
    "api.semanticscholar.org": 1.6,       # 1 request/second cumulative (key terms); margin for network jitter
    "export.arxiv.org": 3.0,              # arXiv API terms: one request every 3 seconds
    "ieeexploreapi.ieee.org": 0.15,       # key: 10 calls/second (plus the daily cap below)
    "eutils.ncbi.nlm.nih.gov": 0.12 if _KEYED_NCBI else 0.35,  # 10/s with key, 3/s without
    "api.openalex.org": 0.12,             # 10/s without a key, 30/s with one
    "api.openalex.org#search": 1.05,      # complex boolean and semantic searches: about 1/s
    "api.crossref.org": 0.12,             # polite pool, DOI lookups: 10/s
    "api.crossref.org#search": 0.35,      # polite pool, queries: 3/s
    "www.ebi.ac.uk": 0.2,                 # Europe PMC: no published number; returned 503s when hammered
    "api.reporter.nih.gov": 1.1,          # NIH RePORTER: no more than 1 request per second
    "clinicaltrials.gov": 1.3,            # ClinicalTrials.gov: about 50 requests per minute
    "api.unpaywall.org": 0.12,
    "icite.od.nih.gov": 0.25,
    "api.ies.ed.gov": 0.5,                # ERIC: no published number; stay gentle
    "share.osf.io": 1.0,                  # OSF/SHARE search: no published number
    "api.core.ac.uk": 6.5,                # CORE free tier: about 10 requests per minute
    "api.elsevier.com": 0.15,             # Scopus Search: 9 requests/second, 20,000 a week per key
}
PACE_DIR = None  # set from CACHE_DIR at first use, so tests can redirect it
_pace_lock = threading.Lock()  # threads within one run; the lock file covers separate runs
_LOCK_STALE = 30  # seconds: a lock older than this is left over from a crashed run


def _cache_path(url, data):
    # Hash covers URL and POST body; keys in the URL never reach the filename.
    h = hashlib.sha256((url + "|" + (data or b"").decode("utf-8", "ignore")).encode()).hexdigest()
    return os.path.join(CACHE_DIR, h[:2], h)


def _pace_paths(host):
    d = PACE_DIR or os.path.join(CACHE_DIR, "pace")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, host + ".last"), os.path.join(d, host + ".lock")


def _acquire(lock):
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > _LOCK_STALE:
                    os.remove(lock)
                    continue
            except OSError:
                pass
            time.sleep(0.05)


def _pace_key(url):
    """Pace bucket for a URL: the host, or host#search for search queries with a stricter published limit."""
    parts = urllib.parse.urlsplit(url)
    host, query = parts.netloc, urllib.parse.parse_qs(parts.query)
    if host == "api.openalex.org" and ("search" in query or ".search:" in query.get("filter", [""])[0]):
        return host + "#search"
    if host == "api.crossref.org" and "query" in query:
        return host + "#search"
    return host


def _pace(host):
    """Wait until `host`'s minimum gap has passed since the last call from any run, then record this one."""
    gap = _PACE.get(host)
    if not gap:
        return
    last_path, lock = _pace_paths(host.replace("#", "_"))
    with _pace_lock:
        _acquire(lock)
        try:
            try:
                with open(last_path) as f:
                    last = float(f.read() or 0)
            except (OSError, ValueError):
                last = 0.0
            wait = last + gap - time.time()
            if wait > 0:
                time.sleep(min(wait, gap))  # never sleep longer than one gap (guards against a clock jump)
            with open(last_path, "w") as f:
                f.write(repr(time.time()))
        finally:
            with contextlib.suppress(OSError):
                os.remove(lock)


def get(url, as_json=True, retries=3, headers=None, data=None, store=True):
    path = _cache_path(url, data)
    # IEEE's API terms allow showing content only in response to a query, so IEEE responses are never stored.
    local = url.startswith(("http://localhost", "http://127.0.0.1"))
    cacheable = store and not NO_CACHE and not local and "ieeexploreapi.ieee.org" not in url
    ttl = FRESH_TTL if (SORT == "recent" or DAYS) else CACHE_TTL
    if cacheable and os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
        with open(path, "rb") as f:
            body = f.read()
        return json.loads(body) if as_json else body
    host = _pace_key(url)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    for attempt in range(retries + 1):
        _pace(host)
        try:
            with urllib.request.urlopen(req, timeout=25, context=SSL_CTX) as resp:
                body = resp.read()
            break
        except urllib.error.HTTPError as exc:
            # 429 = rate limited: exponential backoff 2s, 4s, 8s, then give up.
            if exc.code != 429 or attempt == retries:
                raise
            time.sleep(2 ** (attempt + 1))
    if cacheable:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(body)
    return json.loads(body) if as_json else body


def clean(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return " ".join(text.split())


def trim(text):
    text = clean(text)
    return text if len(text) <= ABSTRACT_CHARS else text[:ABSTRACT_CHARS].rsplit(" ", 1)[0] + "..."


def norm_doi(doi):
    if not doi:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip(), flags=re.I).lower()


def norm_title(title):
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def rec(source, title, authors, year, venue, doi, url, abstract, citations, oa_pdf, date="", **ids):
    authors = [a for a in authors if a]
    r = {
        "title": clean(title),
        "authors": authors[:3] + (["et al."] if len(authors) > 3 else []),
        "year": year,
        "venue": clean(venue),
        "doi": norm_doi(doi),
        "url": url or (f"https://doi.org/{norm_doi(doi)}" if doi else ""),
        "abstract": trim(abstract),
        "citations": citations,
        "oa_pdf": oa_pdf or "",
        "sources": [source],
    }
    if FULL:
        # Extra fields only in --full mode, so default output never changes.
        r.update(authors=authors, abstract=clean(abstract)[:FULL_ABSTRACT_CHARS], date=date or (str(year) if year else ""),
                 **{k: v for k, v in ids.items() if v})
    return r


FULL_ABSTRACT_CHARS = 2500


def since_date(since):
    """Earliest date as YYYY-MM-DD from --days (wins) or --since year, else None."""
    if DAYS:
        return time.strftime("%Y-%m-%d", time.localtime(time.time() - DAYS * 86400))
    return f"{since}-01-01" if since else None


def in_window(date_str):
    """True unless --days is set and the item's YYYY-MM-DD date is older than the window."""
    if not DAYS or not date_str or len(date_str) < 10:
        return True
    return date_str[:10] >= since_date(None)


# ---------- OpenAlex ----------

OA_SELECT = "id,doi,display_name,publication_year,publication_date,cited_by_count,open_access,authorships,primary_location,abstract_inverted_index,ids"


def oa_abstract(inv):
    if not inv:
        return ""
    words = sorted((pos, w) for w, positions in inv.items() for pos in positions)
    return " ".join(w for _, w in words)


def oa_rec(w):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    return rec(
        "openalex",
        w.get("display_name"),
        [(a.get("author") or {}).get("display_name") for a in w.get("authorships") or []],
        w.get("publication_year"),
        src.get("display_name"),
        w.get("doi"),
        w.get("doi") or loc.get("landing_page_url") or w.get("id"),
        oa_abstract(w.get("abstract_inverted_index")),
        w.get("cited_by_count"),
        (w.get("open_access") or {}).get("oa_url"),
        date=w.get("publication_date") or "",
        pmid=((w.get("ids") or {}).get("pmid") or "").rsplit("/", 1)[-1],
        pmcid=((w.get("ids") or {}).get("pmcid") or "").rsplit("/", 1)[-1],
        openalex_id=(w.get("id") or "").rsplit("/", 1)[-1],
    )


def openalex(q, limit, since):
    params = {"search": q, "per-page": limit, "select": OA_SELECT}
    start = since_date(since)
    filters = [f"from_publication_date:{start}"] if start else []
    if SORT == "recent":
        # Date sort on plain `search` surfaces loose matches; require the terms in title/abstract.
        params.pop("search")
        filters += ["title_and_abstract.search:" + q.replace(",", " "),
                    "to_publication_date:" + time.strftime("%Y-%m-%d")]
        params["sort"] = "publication_date:desc"
    if filters:
        params["filter"] = ",".join(filters)
    for k, env in (("api_key", "OPENALEX_API_KEY"), ("mailto", "RESEARCH_EMAIL")):
        if os.environ.get(env):
            params[k] = os.environ[env]
    data = get("https://api.openalex.org/works?" + urllib.parse.urlencode(params))
    return [oa_rec(w) for w in data.get("results", [])]


# ---------- Semantic Scholar ----------

def s2(q, limit, since):
    if SORT == "recent":
        raise SkipSource("Semantic Scholar search has no newest-first sort")
    params = {
        "query": q,
        "limit": limit,
        "fields": "title,year,publicationDate,venue,externalIds,abstract,citationCount,openAccessPdf,authors,url",
    }
    if DAYS:
        params["publicationDateOrYear"] = f"{since_date(since)}:"
    elif since:
        params["year"] = f"{since}-"
    key = os.environ.get("S2_API_KEY")
    data = get(
        "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(params),
        headers={"x-api-key": key} if key else None,
        retries=3 if key else 1,  # the keyless pool is usually saturated; don't stall the search
    )
    out = []
    for p in data.get("data") or []:
        ids = p.get("externalIds") or {}
        doi = ids.get("DOI") or (f"10.48550/arXiv.{ids['ArXiv']}" if ids.get("ArXiv") else "")
        out.append(rec(
            "s2", p.get("title"), [a.get("name") for a in p.get("authors") or []],
            p.get("year"), p.get("venue"), doi, p.get("url"), p.get("abstract"),
            p.get("citationCount"), (p.get("openAccessPdf") or {}).get("url"),
            date=p.get("publicationDate") or "", pmid=ids.get("PubMed", ""), pmcid=ids.get("PubMedCentral", ""),
            arxiv_id=ids.get("ArXiv", ""),
        ))
    return [r for r in out if in_window(r.get("date", ""))] if FULL else out


# ---------- Crossref ----------

def crossref(q, limit, since):
    params = {
        "query": q,
        "rows": limit,
        "select": "DOI,title,author,issued,container-title,is-referenced-by-count,abstract,URL",
    }
    if since or DAYS:
        params["filter"] = f"from-pub-date:{since_date(since)}"
    if EMAIL:
        params["mailto"] = EMAIL
    if SORT == "recent":
        params.update(sort="published", order="desc")
    data = get("https://api.crossref.org/works?" + urllib.parse.urlencode(params))
    out = []
    for it in (data.get("message") or {}).get("items", []):
        parts = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
        year = parts[0]
        out.append(rec(
            "crossref", (it.get("title") or [""])[0],
            [" ".join(filter(None, [a.get("given"), a.get("family")])) for a in it.get("author") or []],
            year, (it.get("container-title") or [""])[0], it.get("DOI"), it.get("URL"),
            it.get("abstract"), it.get("is-referenced-by-count"), "",
            date="-".join(f"{x:02d}" for x in parts if x),
        ))
    return out


# ---------- Europe PMC (PubMed, PMC, medRxiv/bioRxiv) ----------

def europepmc(q, limit, since):
    if DAYS:
        query = f"({q}) AND (FIRST_PDATE:[{since_date(since)} TO {time.strftime('%Y-%m-%d')}])"
    else:
        query = f"({q})" + (f" AND PUB_YEAR:[{since} TO 3000]" if since else "")
    params = {"query": query, "format": "json", "resultType": "core", "pageSize": limit}
    if SORT == "recent":
        params["sort"] = "P_PDATE_D desc"
    data = get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params))
    out = []
    for r in (data.get("resultList") or {}).get("result", []):
        journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title") or r.get("bookOrReportDetails", {}).get("publisher", "")
        if r.get("source") == "PPR":
            journal = journal or "preprint"
        oa_pdf = ""
        for u in (r.get("fullTextUrlList") or {}).get("fullTextUrl", []):
            if u.get("availabilityCode") == "OA" and u.get("documentStyle") == "pdf":
                oa_pdf = u.get("url")
                break
        pid = r.get("pmid")
        out.append(rec(
            "europepmc", r.get("title"), [a.strip() for a in (r.get("authorString") or "").split(",")],
            int(r["pubYear"]) if str(r.get("pubYear", "")).isdigit() else None, journal, r.get("doi"),
            f"https://pubmed.ncbi.nlm.nih.gov/{pid}/" if pid else "", r.get("abstractText"),
            r.get("citedByCount"), oa_pdf,
            date=r.get("firstPublicationDate") or "", pmid=pid or "", pmcid=r.get("pmcid") or "",
            is_oa=r.get("isOpenAccess") == "Y",
        ))
    return out


# ---------- arXiv ----------

STOPWORDS = {"a", "an", "and", "the", "of", "for", "in", "on", "to", "with", "by", "or", "vs", "via", "from", "using", "how", "what"}
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


def arxiv(q, limit, since):
    # arXiv ANDs every term, and a stopword like "of" zeroes the result set.
    words = [w for w in re.findall(r"[A-Za-z0-9-]+", q) if w.lower() not in STOPWORDS]
    terms = " AND ".join(f"all:{w}" for w in words)
    if q.startswith("raw:"):
        terms = q[4:]  # caller supplies arXiv query syntax as-is (e.g. cat:cs.AI AND abs:agent)
    params = {"search_query": terms, "max_results": limit * 2 if (since or DAYS) else limit, "sortBy": "submittedDate" if SORT == "recent" else "relevance", "sortOrder": "descending"}
    root = ET.fromstring(get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params), as_json=False))  # noqa: S314 - fixed HTTPS API hosts; expat >= 2.4.1 limits entity expansion
    out = []
    for e in root.findall(f"{ATOM}entry"):
        year = int((e.findtext(f"{ATOM}published") or "0")[:4] or 0) or None
        published = (e.findtext(f"{ATOM}published") or "")[:10]
        if (since and year and year < since) or not in_window(published):
            continue
        abs_url = (e.findtext(f"{ATOM}id") or "").strip()
        aid = re.sub(r"v\d+$", "", abs_url.rsplit("/abs/", 1)[-1])
        doi = e.findtext(f"{ARXIV}doi") or f"10.48550/arXiv.{aid}"
        out.append(rec(
            "arxiv", e.findtext(f"{ATOM}title"),
            [a.findtext(f"{ATOM}name") for a in e.findall(f"{ATOM}author")],
            year, "arXiv", doi, abs_url, e.findtext(f"{ATOM}summary"), None,
            f"https://arxiv.org/pdf/{aid}",
            date=published, arxiv_id=aid,
        ))
    return out[:limit]



# ---------- PubMed (NCBI E-utilities) ----------

def _ncbi(params):
    params = dict(params, tool="research-sources")
    if EMAIL:
        params["email"] = EMAIL
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    return params


def pubmed(q, limit, since):
    term = q + (f" AND {since_date(since).replace('-', '/')}:3000[dp]" if (since or DAYS) else "")
    ids = get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(
        _ncbi({"db": "pubmed", "term": term, "retmax": limit, "retmode": "json", "sort": "pub_date" if SORT == "recent" else "relevance"}))
    )["esearchresult"]["idlist"]
    if not ids:
        return []
    root = ET.fromstring(get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode(  # noqa: S314 - fixed HTTPS API host; expat >= 2.4.1 limits entity expansion
        _ncbi({"db": "pubmed", "id": ",".join(ids), "retmode": "xml"})), as_json=False))
    out = []
    for art in root.findall(".//PubmedArticle"):
        pmid = art.findtext(".//PMID")
        a = art.find(".//Article")
        authors = [" ".join(filter(None, [x.findtext("ForeName"), x.findtext("LastName")])) or x.findtext("CollectiveName")
                   for x in a.findall(".//Author")]
        year = a.findtext(".//JournalIssue/PubDate/Year") or (a.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4]
        doi = next((e.text for e in art.findall(".//ArticleId") if e.get("IdType") == "doi"), "")
        abstract = " ".join("".join(t.itertext()) for t in a.findall(".//AbstractText"))
        out.append(rec("pubmed", "".join(a.find("ArticleTitle").itertext()), authors,
                       int(year) if year.isdigit() else None, a.findtext(".//Journal/Title"), doi,
                       f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", abstract, None, "",
                       date=year, pmid=pmid,
                       pmcid=next((e.text for e in art.findall(".//ArticleId") if e.get("IdType") == "pmc"), "")))
    return out


# ---------- IEEE Xplore ----------

IEEE_DAILY_CAP = 180  # IEEE allows 200/day; keep a margin


def _ieee_off_path():
    return os.path.join(CACHE_DIR, "ieee_off_" + time.strftime("%Y-%m-%d") + ".txt")


def _ieee_budget():
    """Count fresh IEEE calls per day; refuse past the cap."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, "ieee_calls_" + time.strftime("%Y-%m-%d") + ".txt")
    with _pace_lock:
        n = 0
        if os.path.exists(path):
            with open(path) as f:
                n = int(f.read() or 0)
        if n >= IEEE_DAILY_CAP:
            raise SkipSource(f"IEEE daily cap reached ({n}/{IEEE_DAILY_CAP}); resets tomorrow")
        with open(path, "w") as f:
            f.write(str(n + 1))

def ieee(q, limit, since):
    key = os.environ.get("IEEE_API_KEY")
    if not key:
        raise SkipSource("no IEEE_API_KEY in .env")
    if os.path.exists(_ieee_off_path()):
        raise SkipSource("IEEE refused the key earlier today (not activated yet?); retrying tomorrow")
    params = {"querytext": q, "max_records": min(limit, 200), "apikey": key, "format": "json"}
    if SORT == "recent":
        params.update(sort_field="publication_year", sort_order="desc")
    if since or DAYS:
        params["start_year"] = since_date(since)[:4]
    url = "https://ieeexploreapi.ieee.org/api/v1/search/articles?" + urllib.parse.urlencode(params)
    _ieee_budget()  # IEEE responses are never cached, so every call counts against the daily limit
    try:
        data = get(url)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            # Key not active yet (IEEE enables keys by hand) or revoked: stop trying today.
            os.makedirs(CACHE_DIR, exist_ok=True)
            with open(_ieee_off_path(), "w") as f:
                f.write(str(exc.code))
        raise RuntimeError(f"IEEE HTTP {exc.code}") from None  # keeps the key out of error text
    out = []
    for a in data.get("articles") or []:
        authors = [x.get("full_name") for x in ((a.get("authors") or {}).get("authors") or [])]
        y = str(a.get("publication_year", ""))
        out.append(rec("ieee", a.get("title"), authors, int(y) if y.isdigit() else None,
                       a.get("publication_title"), a.get("doi"), a.get("html_url") or a.get("pdf_url"),
                       a.get("abstract"), a.get("citing_paper_count"),
                       a.get("pdf_url") if a.get("access_type") == "OPEN_ACCESS" else ""))
    return out


# ---------- Zotero (local library; Zotero 7 with its local API enabled) ----------

def zotero(q, limit, since):
    try:
        items = get("http://localhost:23119/api/users/0/items?" + urllib.parse.urlencode(
            {"q": q, "qmode": "everything", "limit": limit, "itemType": "-attachment || note"}))
    except (urllib.error.URLError, ConnectionError):
        raise SkipSource("Zotero not reachable (open Zotero; Settings > Advanced > allow other applications to communicate)") from None
    out = []
    for it in items:
        d = it.get("data") or {}
        y = (d.get("date") or "")[:4]
        if since and y.isdigit() and int(y) < since:
            continue
        authors = [" ".join(filter(None, [c.get("firstName"), c.get("lastName")])) or c.get("name")
                   for c in d.get("creators") or []]
        r = rec("zotero", d.get("title"), authors, int(y) if y.isdigit() else None,
                d.get("publicationTitle") or d.get("proceedingsTitle"), d.get("DOI"), d.get("url"),
                d.get("abstractNote"), None, "")
        r["zotero_key"] = it.get("key")
        out.append(r)
    return out


def _and_query(q):
    """Plain words -> 'w1 AND w2 ...' (ERIC and CORE otherwise OR the words). Queries with operators or quotes pass as-is."""
    if re.search(r'"|\bAND\b|\bOR\b|\bNOT\b|:', q):
        return q
    words = [w for w in re.findall(r"[\w-]+", q) if w.lower() not in STOPWORDS]
    return " AND ".join(words) or q


def _year(s):
    s = str(s or "")[:4]
    return int(s) if s.isdigit() else None


# ---------- ERIC (education research, US Dept of Education) ----------

def eric(q, limit, since):
    query = _and_query(q) + (f" AND publicationdateyear:[{since_date(since)[:4]} TO *]" if (since or DAYS) else "")
    params = {"search": query, "format": "json", "rows": min(limit, 2000),
              "fields": "id,title,author,publicationdateyear,source,description,url,e_fulltextauth,peerreviewed"}
    data = get("https://api.ies.ed.gov/eric/?" + urllib.parse.urlencode(params))
    out = []
    for d in (data.get("response") or {}).get("docs", []):
        eid = d.get("id", "")
        url = d.get("url") or ""
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", url) if "doi.org/" in url else ""
        r = rec("eric", d.get("title"), d.get("author") or [], _year(d.get("publicationdateyear")),
                d.get("source"), doi, f"https://eric.ed.gov/?id={eid}", d.get("description"), None,
                f"https://files.eric.ed.gov/fulltext/{eid}.pdf" if d.get("e_fulltextauth") == 1 else "",
                eric_id=eid)
        out.append(r)
    return out


# ---------- OSF preprints (PsyArXiv, SocArXiv, OSF Preprints; via the SHARE/OSF search index) ----------

def _vals(card, key):
    return [v.get("@value") for v in card.get(key) or [] if isinstance(v, dict) and v.get("@value")]


def osf(q, limit, since):
    params = {"cardSearchText": q, "cardSearchFilter[resourceType]": "Preprint",
              "page[size]": min(limit, 100), "acceptMediatype": "application/json"}
    if SORT == "recent":
        params["sort"] = "-dateCreated"
    start = since_date(since)
    if start:
        params["cardSearchFilter[dateCreated][after]"] = start
    data = get("https://share.osf.io/trove/index-card-search?" + urllib.parse.urlencode(params))
    out = []
    for card in data.get("data") or []:
        ids = [i for c in [card] for i in _vals(c, "identifier")]
        doi = next((i for i in ids if "doi.org/" in i), "")
        date = (_vals(card, "datePublished") or _vals(card, "dateCreated") or [""])[0]
        if (since and _year(date) and _year(date) < since) or not in_window(date):
            continue
        venue = next((v for p in card.get("publisher") or [] for v in _vals(p, "name")), "") or "OSF Preprints"
        out.append(rec("osf", (_vals(card, "title") or [""])[0],
                       [n for c in card.get("creator") or [] for n in _vals(c, "name")[:1]],
                       _year(date), venue, doi, card.get("@id"), (_vals(card, "description") or [""])[0],
                       None, "", date=date[:10]))
    return out[:limit]


# ---------- CORE (open-access repositories, theses, grey literature; free key) ----------

def core(q, limit, since):
    key = os.environ.get("CORE_API_KEY")
    if not key:
        raise SkipSource("no CORE_API_KEY in .env")
    query = _and_query(q) + (f" AND yearPublished>={since_date(since)[:4]}" if (since or DAYS) else "")
    params = {"q": query, "limit": min(limit, 100)}
    if SORT == "recent":
        params["sort"] = "recency"
    try:
        data = get("https://api.core.ac.uk/v3/search/works?" + urllib.parse.urlencode(params),
                   headers={"Authorization": "Bearer " + key})
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"CORE HTTP {exc.code}") from None
    out = []
    for w in data.get("results") or []:
        out.append(rec("core", w.get("title"), [a.get("name") for a in w.get("authors") or []],
                       _year(w.get("yearPublished")), w.get("publisher") or (w.get("journals") or [{}])[0].get("title", ""),
                       w.get("doi"), next((lk.get("url") for lk in w.get("links") or [] if lk.get("type") == "display"), "")
                       or f"https://core.ac.uk/works/{w.get('id')}",
                       w.get("abstract"), w.get("citationCount"), w.get("downloadUrl") or "",
                       date=(w.get("publishedDate") or "")[:10], core_id=str(w.get("id") or "")))
    return out


# ---------- Scopus (Elsevier; needs an institutional subscription, works on the institution's network or VPN) ----------

SCOPUS_FIELDS = re.compile(r"\b(TITLE-ABS-KEY|TITLE|ABS|KEY|AUTH|SRCTITLE|DOI|PUBYEAR|AFFIL|ALL)\s*\(", re.I)


def scopus_query(q):
    """Plain words -> TITLE-ABS-KEY(w1 AND w2 ...); queries with Scopus field codes pass as-is."""
    return q if SCOPUS_FIELDS.search(q) else f"TITLE-ABS-KEY({_and_query(q)})"


def scopus(q, limit, since):
    key = os.environ.get("SCOPUS_API_KEY")
    if not key:
        raise SkipSource("no SCOPUS_API_KEY in .env")
    base = {"query": scopus_query(q), "view": "COMPLETE"}
    start = since_date(since)
    if start:
        base["date"] = f"{start[:4]}-{time.localtime().tm_year + 1}"
    base["sort"] = "-coverDate" if SORT == "recent" else "relevancy"  # Scopus defaults to newest first
    out, offset = [], 0
    while len(out) < limit:
        params = dict(base, count=min(25, limit - len(out)), start=offset)  # COMPLETE view: 25 per page
        try:
            # Never cached, to stay inside Elsevier's API terms.
            data = get("https://api.elsevier.com/content/search/scopus?" + urllib.parse.urlencode(params),
                       headers={"X-ELS-APIKey": key, "Accept": "application/json"}, store=False)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise SkipSource("Scopus refused the key (needs your institution's network or VPN)") from None
            raise RuntimeError(f"Scopus HTTP {exc.code}") from None  # keeps the key out of error text
        entries = [e for e in (data.get("search-results") or {}).get("entry") or [] if not e.get("error")]
        for e in entries:
            date = e.get("prism:coverDate") or ""
            if not in_window(date):
                continue
            authors = [a.get("authname") for a in e.get("author") or []] or [e.get("dc:creator")]
            sid = (e.get("dc:identifier") or "").replace("SCOPUS_ID:", "")
            out.append(rec("scopus", e.get("dc:title"), authors, _year(date), e.get("prism:publicationName"),
                           e.get("prism:doi"), f"https://www.scopus.com/record/display.uri?eid={e.get('eid')}&origin=resultslist",
                           e.get("dc:description"), int(e["citedby-count"]) if str(e.get("citedby-count", "")).isdigit() else None,
                           "", date=date, pmid=e.get("pubmed-id") or "", scopus_id=sid))
        if len(entries) < params["count"]:
            break
        offset += len(entries)
    return out[:limit]


class SkipSource(Exception):
    """A source that can't run in this setup (missing key, app closed)."""


FETCHERS = {"openalex": openalex, "s2": s2, "crossref": crossref, "europepmc": europepmc,
            "arxiv": arxiv, "pubmed": pubmed, "ieee": ieee, "zotero": zotero,
            "eric": eric, "osf": osf, "core": core, "scopus": scopus}


def merge(ranked_lists):
    """Merge per-source ranked lists; score by reciprocal-rank fusion."""
    merged, by_doi, by_title = [], {}, {}
    for results in ranked_lists:
        for rank, r in enumerate(results):
            if not r["title"]:
                continue
            key_d, key_t = r["doi"], norm_title(r["title"])
            hit = by_doi.get(key_d) if key_d else None
            hit = hit or by_title.get(key_t)
            score = 1.0 / (10 + rank)
            if hit is None:
                r["score"] = score
                merged.append(r)
                hit = r
            else:
                hit["score"] += score
                for src in r["sources"]:
                    if src not in hit["sources"]:
                        hit["sources"].append(src)
                for f in ("doi", "url", "abstract", "venue", "year", "oa_pdf", "date", "pmid", "pmcid", "arxiv_id", "is_oa"):
                    if not hit.get(f) and r.get(f):
                        hit[f] = r[f]
                if (r.get("citations") or 0) > (hit.get("citations") or 0):
                    hit["citations"] = r["citations"]
                if len(hit["authors"]) < len(r["authors"]):
                    hit["authors"] = r["authors"]
            if hit["doi"]:
                by_doi[hit["doi"]] = hit
            by_title[norm_title(hit["title"])] = hit
    merged.sort(key=lambda r: r["score"], reverse=True)
    for r in merged:
        r["score"] = round(r["score"], 3)
    return merged


def cmd_search(args):
    spec = {"default": DEFAULT_SOURCES, "all": ALL_SOURCES, "wide": DEFAULT_SOURCES + EXTRA_SOURCES}.get(args.sources)
    sources = spec or [s.strip() for s in args.sources.split(",") if s.strip() in FETCHERS]
    failed, skipped, per_source = [], [], {}

    def run(name):
        try:
            return name, FETCHERS[name](args.query, args.limit, args.since), None
        except SkipSource as exc:
            return name, [], "SKIP:" + str(exc)
        except Exception as exc:  # noqa: BLE001
            return name, [], str(exc)

    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        outcomes = list(pool.map(run, sources))
    lists = []
    for name, results, err in outcomes:
        per_source[name] = len(results)
        if err and err.startswith("SKIP:"):
            skipped.append({"source": name, "reason": err[5:]})
        elif err:
            failed.append({"source": name, "error": err})
        lists.append(results)
    merged = merge(lists)
    if SORT == "recent":
        # Publisher records sometimes carry impossible dates (e.g. 2116); drop them.
        merged = [r for r in merged if not r.get("year") or r["year"] <= time.localtime().tm_year]
        merged.sort(key=lambda r: (r.get("year") or 0, r["score"]), reverse=True)
    print(json.dumps({
        "query": args.query,
        "since": args.since,
        "per_source": per_source,
        "failed_sources": failed,
        "skipped_sources": skipped,
        "total_unique": len(merged),
        "results": merged,
    }, ensure_ascii=False))


def resolve_openalex(ident):
    ident = ident.strip()
    if re.match(r"^W\d+$", ident):
        path = ident
    elif re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", ident):
        path = "doi:10.48550/arXiv." + re.sub(r"v\d+$", "", ident)
    else:
        path = "doi:" + norm_doi(ident)
    return get(f"https://api.openalex.org/works/{path}?select=id,display_name,referenced_works,cited_by_count")


def cmd_chase(args):
    seed = resolve_openalex(args.id)
    wid = seed["id"].rsplit("/", 1)[-1]
    out = {"seed": {"id": wid, "title": seed.get("display_name"), "cited_by_count": seed.get("cited_by_count")}}
    if args.direction in ("both", "refs"):
        ids = [r.rsplit("/", 1)[-1] for r in seed.get("referenced_works") or []]
        refs = []
        for i in range(0, len(ids), 50):
            params = {"filter": "openalex:" + "|".join(ids[i:i + 50]), "per-page": 50, "select": OA_SELECT}
            refs += [oa_rec(w) for w in get("https://api.openalex.org/works?" + urllib.parse.urlencode(params)).get("results", [])]
        refs.sort(key=lambda r: r.get("citations") or 0, reverse=True)
        out["references_total"] = len(ids)
        out["references"] = refs[: args.limit]
    if args.direction in ("both", "cited-by"):
        params = {"filter": f"cites:{wid}", "sort": "cited_by_count:desc", "per-page": args.limit, "select": OA_SELECT}
        data = get("https://api.openalex.org/works?" + urllib.parse.urlencode(params))
        out["cited_by_total"] = (data.get("meta") or {}).get("count")
        out["cited_by"] = [oa_rec(w) for w in data.get("results", [])]
    print(json.dumps(out, ensure_ascii=False))


def cmd_trials(args):
    params = {"query.term": args.query, "pageSize": args.limit, "format": "json", "countTotal": "true"}
    if args.status:
        params["filter.overallStatus"] = args.status
    data = get("https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params))
    out = []
    for st in data.get("studies", []):
        p = st.get("protocolSection") or {}
        ident, status = p.get("identificationModule") or {}, p.get("statusModule") or {}
        design = p.get("designModule") or {}
        nct = ident.get("nctId")
        out.append({
            "nct_id": nct, "title": ident.get("briefTitle"),
            "sponsor": ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name"),
            "status": status.get("overallStatus"),
            "start": (status.get("startDateStruct") or {}).get("date"),
            "phase": design.get("phases"), "type": design.get("studyType"),
            "enrollment": (design.get("enrollmentInfo") or {}).get("count"),
            "conditions": (p.get("conditionsModule") or {}).get("conditions"),
            "summary": trim((p.get("descriptionModule") or {}).get("briefSummary")),
            "url": f"https://clinicaltrials.gov/study/{nct}",
        })
    print(json.dumps({"query": args.query, "total": data.get("totalCount"), "results": out}, ensure_ascii=False))


def cmd_grants(args):
    crit = {"advanced_text_search": {"operator": "and", "search_field": "projecttitle,terms,abstracttext",
                                     "search_text": args.query}}
    if args.since:
        crit["fiscal_years"] = list(range(args.since, time.localtime().tm_year + 2))
    body = json.dumps({"criteria": crit, "limit": args.limit, "offset": 0,
                       "sort_field": "fiscal_year", "sort_order": "desc"}).encode()
    data = get("https://api.reporter.nih.gov/v2/projects/search", data=body,
               headers={"Content-Type": "application/json"})
    out = []
    for p in data.get("results", []):
        out.append({
            "project": p.get("project_num"), "title": p.get("project_title"),
            "pis": [x.get("full_name") for x in p.get("principal_investigators") or []],
            "org": (p.get("organization") or {}).get("org_name"),
            "fiscal_year": p.get("fiscal_year"), "award": p.get("award_amount"),
            "agency": (p.get("agency_ic_admin") or {}).get("abbreviation"),
            "abstract": trim(p.get("abstract_text")),
            "url": p.get("project_detail_url"),
        })
    print(json.dumps({"query": args.query, "total": (data.get("meta") or {}).get("total"), "results": out}, ensure_ascii=False))


def cmd_oa(args):
    if not EMAIL:
        sys.exit("Unpaywall needs RESEARCH_EMAIL in research-sources/.env")
    d = get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(norm_doi(args.doi))}?email={urllib.parse.quote(EMAIL)}")
    best = d.get("best_oa_location") or {}
    print(json.dumps({"doi": d.get("doi"), "title": d.get("title"), "is_oa": d.get("is_oa"),
                      "oa_status": d.get("oa_status"), "best_pdf": best.get("url_for_pdf"),
                      "best_url": best.get("url"),
                      "locations": [loc.get("url_for_pdf") or loc.get("url") for loc in d.get("oa_locations") or []]},
                     ensure_ascii=False))


# ---------- keep: save papers a skill used into Zotero ----------

ZOTERO = "http://127.0.0.1:23119"
KEEP_COLLECTION = "Research-Source Skill"
KEEP_QUEUE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "keep_queue.jsonl")
CACHE_MAX_MB = 300

CROSSREF_TYPES = {  # Crossref type -> (Zotero item type, field holding the venue)
    "journal-article": ("journalArticle", "publicationTitle"),
    "proceedings-article": ("conferencePaper", "proceedingsTitle"),
    "posted-content": ("preprint", "repository"),
    "book-chapter": ("bookSection", "bookTitle"),
    "book": ("book", None),
    "report": ("report", "institution"),
    "dissertation": ("thesis", "university"),
}


class ZoteroClosed(Exception):
    """Zotero desktop isn't running, or its connector port is off."""


def _zotero(path, payload):
    """POST to the Zotero desktop connector (the same local door the browser button uses)."""
    req = urllib.request.Request(ZOTERO + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "X-Zotero-Version": "5.0.97",
                                          "X-Zotero-Connector-API-Version": "3"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed local Zotero URL
            body = resp.read()
    except (urllib.error.URLError, ConnectionError) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            raise
        raise ZoteroClosed(str(exc)) from None
    return json.loads(body) if body.strip() else {}


def _in_zotero(doi):
    """True if an item with this DOI is already in the library (local API search)."""
    try:
        items = get(f"http://127.0.0.1:23119/api/users/0/items?q={urllib.parse.quote(doi)}&qmode=everything&limit=10")
    except urllib.error.HTTPError:
        return False  # local API off: fall back to letting Zotero's own duplicate detection handle it
    except (urllib.error.URLError, ConnectionError):
        raise ZoteroClosed("local API unreachable") from None
    return any(norm_doi((i.get("data") or {}).get("DOI")) == doi for i in items)


def _to_doi(raw):
    kind, val = _ident(raw)
    if kind == "doi":
        return val
    if kind == "arxiv":
        return "10.48550/arxiv." + val
    w = get("https://api.openalex.org/works/" + _oa_path(kind, val) + "?select=doi")
    doi = norm_doi(w.get("doi"))
    if not doi:
        raise ValueError(f"no DOI found for {raw}")
    return doi


def _pdf_url(doi):
    """A legal open-access PDF: Unpaywall first, then arXiv by DOI. Empty if none."""
    if doi.startswith("10.48550/arxiv."):
        return "https://arxiv.org/pdf/" + doi.split("arxiv.", 1)[1]
    if EMAIL:
        try:
            d = get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?email={urllib.parse.quote(EMAIL)}")
            for loc in [d.get("best_oa_location")] + (d.get("oa_locations") or []):
                if loc and loc.get("url_for_pdf"):
                    return loc["url_for_pdf"]
        except urllib.error.HTTPError:
            pass
    return ""


def _openalex_as_crossref(doi):
    """For DOIs Crossref doesn't hold (arXiv and other DataCite DOIs): OpenAlex data in Crossref's shape."""
    w = get(f"https://api.openalex.org/works/doi:{doi}?select=display_name,authorships,publication_date,type,primary_location")
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    names = [(a.get("author") or {}).get("display_name") or "" for a in w.get("authorships") or []]
    return {
        "title": [w.get("display_name") or ""],
        "author": [{"given": " ".join(n.split()[:-1]), "family": n.split()[-1] if n else ""} for n in names],
        "issued": {"date-parts": [[int(x) for x in (w.get("publication_date") or "").split("-") if x.isdigit()]]},
        "type": "posted-content" if (w.get("type") == "preprint" or doi.startswith("10.48550/")) else "journal-article",
        "container-title": ["arXiv" if doi.startswith("10.48550/") else src],
    }


def build_item(doi, by, why, today=None):
    """A Zotero item (connector JSON) for a DOI: Crossref, else OpenAlex; OpenAlex fills a missing abstract."""
    try:
        cr = get("https://api.crossref.org/works/" + urllib.parse.quote(doi)
                 + (f"?mailto={urllib.parse.quote(EMAIL)}" if EMAIL else ""))["message"]
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        cr = _openalex_as_crossref(doi)
    itype, venue_field = CROSSREF_TYPES.get(cr.get("type"), ("journalArticle", "publicationTitle"))
    parts = ((cr.get("issued") or {}).get("date-parts") or [[None]])[0]
    abstract = clean(cr.get("abstract"))
    if not abstract:
        try:
            abstract = clean(oa_abstract(get(f"https://api.openalex.org/works/doi:{doi}?select=abstract_inverted_index")
                                         .get("abstract_inverted_index")))
        except urllib.error.HTTPError:
            abstract = ""
    item = {
        "itemType": itype,
        "title": clean((cr.get("title") or [""])[0]),
        "creators": [{"firstName": a.get("given", ""), "lastName": a.get("family") or a.get("name", ""), "creatorType": "author"}
                     for a in cr.get("author") or []],
        "date": "-".join(f"{x:02d}" if i else str(x) for i, x in enumerate(p for p in parts if p)),
        "DOI": doi,
        "url": f"https://doi.org/{doi}",
        "abstractNote": abstract,
        "tags": [{"tag": "claude-find"}, {"tag": f"found-by:{by}"}],
        "extra": f"Added by research-sources on {today or time.strftime('%Y-%m-%d')} (skill: {by}; reason: {why}).",
    }
    venue = clean((cr.get("container-title") or [""])[0])
    if venue_field and venue:
        item[venue_field] = venue
    for src, dst in (("volume", "volume"), ("issue", "issue"), ("page", "pages"), ("publisher", "publisher")):
        if cr.get(src) and itype != "preprint":
            item[dst] = cr[src]
    pdf = _pdf_url(doi)
    if pdf:
        item["attachments"] = [{"title": "Full Text PDF", "url": pdf, "mimeType": "application/pdf"}]
    return item


def _collection_target():
    """Zotero target id for the 'Research-Source Skill' collection, or None to save at the library root."""
    data = _zotero("/connector/getSelectedCollection", {})
    for t in data.get("targets") or []:
        if t.get("name") == KEEP_COLLECTION:
            return t["id"]
    return None


PDF_MAX_MB = 60


def _download_pdf(url):
    """Fetch an open-access PDF (paced per host, size-capped). Returns bytes, or None if it isn't a real PDF."""
    _pace(urllib.parse.urlsplit(url).netloc)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/pdf"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:  # noqa: S310 - Unpaywall/arXiv OA PDF URL
            body = resp.read(PDF_MAX_MB * 1024 * 1024 + 1)
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return None
    if len(body) > PDF_MAX_MB * 1024 * 1024 or not body.startswith(b"%PDF-"):
        return None  # landing pages, bot checks and oversized files are skipped, never retried around
    return body


def _save_attachment(session, parent_id, att, body):
    """Zotero 7 no longer downloads attachments named in saveItems: the caller sends the bytes (as the connector does)."""
    meta = {"sessionID": session, "parentItemID": parent_id, "title": att["title"], "url": att["url"],
            "contentType": "application/pdf", "id": parent_id + "-pdf"}
    req = urllib.request.Request(f"{ZOTERO}/connector/saveAttachment?sessionID={session}", data=body,
                                 headers={"Content-Type": "application/pdf", "X-Metadata": json.dumps(meta),
                                          "X-Zotero-Version": "5.0.97", "X-Zotero-Connector-API-Version": "3"})
    try:
        with urllib.request.urlopen(req, timeout=120):  # noqa: S310 - fixed local Zotero URL
            return True
    except (urllib.error.URLError, ConnectionError):
        return False


def _save_items(items):
    """Save items (and their PDFs) through the connector. Returns (collection target or None, PDFs attached)."""
    session = f"rs-{int(time.time() * 1000)}"
    for i, it in enumerate(items):
        it["id"] = f"rs{i}"
    _zotero("/connector/saveItems", {"sessionID": session, "uri": items[0]["url"], "items": items})
    attached = 0
    for it in items:
        for att in it.get("attachments") or []:
            body = _download_pdf(att["url"])
            if body and _save_attachment(session, it["id"], att, body):
                attached += 1
    target = _collection_target()
    if target:
        _zotero("/connector/updateSession", {"sessionID": session, "target": target})
    return target, attached


def _queue_read():
    if not os.path.exists(KEEP_QUEUE):
        return []
    with open(KEEP_QUEUE, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _queue_write(entries):
    if not entries:
        with contextlib.suppress(OSError):
            os.remove(KEEP_QUEUE)
        return
    with open(KEEP_QUEUE, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(e) + "\n" for e in entries)


def cmd_keep(args):
    """Save papers a skill cited or read into Zotero ('Research-Source Skill', tagged), or queue them if Zotero is closed."""
    if args.why not in ("cited", "read", "requested"):
        sys.exit("--why must be cited, read or requested")
    pending = _queue_read() if not args.dry_run else []
    for raw in args.ids:
        try:
            doi = _to_doi(raw)
        except (ValueError, urllib.error.HTTPError) as exc:
            print(json.dumps({"input": raw, "status": "skipped", "reason": str(exc)}))
            continue
        if not any(e["doi"] == doi for e in pending):
            pending.append({"doi": doi, "by": args.by, "why": args.why, "date": time.strftime("%Y-%m-%d")})
    results, still = [], []
    for e in pending:
        try:
            if args.dry_run:
                results.append({"doi": e["doi"], "status": "dry run", "item": build_item(e["doi"], e["by"], e["why"], e["date"])})
                continue
            if _in_zotero(e["doi"]):
                results.append({"doi": e["doi"], "status": "already in Zotero"})
                continue
            item = build_item(e["doi"], e["by"], e["why"], e["date"])
            target, attached = _save_items([item])
            results.append({"doi": e["doi"], "status": "added", "title": item["title"],
                            "pdf": bool(attached),
                            "collection": KEEP_COLLECTION if target else "library root (no 'Research-Source Skill' collection yet)"})
        except ZoteroClosed:
            still.append(e)
            results.append({"doi": e["doi"], "status": "queued", "reason": "Zotero is closed; added next time it is open"})
        except urllib.error.HTTPError as exc:
            results.append({"doi": e["doi"], "status": "failed", "reason": f"HTTP {exc.code}"})
    if not args.dry_run:
        _queue_write(still)
    print(json.dumps({"results": results, "queued": len(still)}, ensure_ascii=False))


def _prune_cache():
    """Keep the response cache under CACHE_MAX_MB by deleting the oldest files (pace files excluded)."""
    if not os.path.isdir(CACHE_DIR):
        return
    files = []
    for root, _, names in os.walk(CACHE_DIR):
        if os.path.basename(root) == "pace":
            continue
        for n in names:
            path = os.path.join(root, n)
            with contextlib.suppress(OSError):
                st = os.stat(path)
                files.append((st.st_mtime, st.st_size, path))
    total = sum(f[1] for f in files)
    limit = CACHE_MAX_MB * 1024 * 1024
    for _, size, path in sorted(files):
        if total <= limit:
            break
        with contextlib.suppress(OSError):
            os.remove(path)
            total -= size


def cmd_status(args):
    keys = ["RESEARCH_EMAIL", "S2_API_KEY", "NCBI_API_KEY", "IEEE_API_KEY", "OPENALEX_API_KEY", "CORE_API_KEY", "SCOPUS_API_KEY"]
    out = {k: bool(os.environ.get(k)) for k in keys}
    out["keep_queue"] = len(_queue_read())  # papers waiting for Zotero to be open
    print(json.dumps(out))


# ---------- lookup / author / similar / fulltext / mesh / metrics ----------

def _ident(ident):
    """Normalize an id into (kind, value): doi | pmid | pmcid | arxiv | openalex."""
    ident = ident.strip()
    low = ident.lower()
    if low.startswith("pmid:") or re.fullmatch(r"\d{5,9}", ident):
        return "pmid", ident.split(":", 1)[-1]
    if low.startswith("pmc"):
        return "pmcid", "PMC" + re.sub(r"\D", "", ident)
    if re.fullmatch(r"W\d+", ident):
        return "openalex", ident
    if low.startswith("arxiv:") or re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", ident):
        return "arxiv", re.sub(r"v\d+$", "", ident.split(":", 1)[-1])
    return "doi", norm_doi(ident)


def _oa_path(kind, val):
    return {"doi": "doi:" + val, "pmid": "pmid:" + val, "pmcid": "pmcid:" + val,
            "arxiv": "doi:10.48550/arXiv." + val, "openalex": val}[kind]


def _s2_id(kind, val):
    return {"doi": "DOI:" + val, "pmid": "PMID:" + val, "pmcid": "PMCID:" + val,
            "arxiv": "ARXIV:" + val}.get(kind)


def _s2_headers():
    key = os.environ.get("S2_API_KEY")
    return {"x-api-key": key} if key else None


def cmd_lookup(args):
    """Resolve each id: metadata, whether Crossref/OpenAlex/S2 know it, citations, retraction flag."""
    ids = [_ident(i) for i in args.ids]
    s2_map = {}
    s2_ids = [_s2_id(k, v) for k, v in ids if _s2_id(k, v)]
    if s2_ids:
        try:
            got = get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=title,year,citationCount,influentialCitationCount,externalIds,venue",
                      data=json.dumps({"ids": s2_ids}).encode(),
                      headers={"Content-Type": "application/json", **(_s2_headers() or {})})
            s2_map = dict(zip(s2_ids, got, strict=False))  # batch returns one entry (or null) per id
        except Exception as exc:  # noqa: BLE001
            s2_map = {"_error": str(exc)}
    out = []
    for (kind, val), raw in zip(ids, args.ids, strict=True):
        row = {"input": raw, "kind": kind, "found_in": [], "errors": {}}
        try:
            w = get("https://api.openalex.org/works/" + _oa_path(kind, val)
                    + "?select=" + OA_SELECT + ",is_retracted,ids")
            row.update(oa_rec(w))
            row.pop("sources", None)
            row["openalex_id"] = w["id"].rsplit("/", 1)[-1]
            row["pmid"] = ((w.get("ids") or {}).get("pmid") or "").rsplit("/", 1)[-1]
            row["is_retracted"] = w.get("is_retracted")
            row["found_in"].append("openalex")
        except urllib.error.HTTPError as exc:
            row["errors"]["openalex"] = exc.code
        doi = row.get("doi") or (val if kind == "doi" else "")
        if doi:
            try:
                cr = get("https://api.crossref.org/works/" + urllib.parse.quote(doi)
                         + (f"?mailto={urllib.parse.quote(EMAIL)}" if EMAIL else ""))["message"]
                row["found_in"].append("crossref")
                row.setdefault("title", clean((cr.get("title") or [""])[0]))
                row["crossref_type"] = cr.get("type")
            except urllib.error.HTTPError as exc:
                row["errors"]["crossref"] = exc.code
        sp = s2_map.get(_s2_id(kind, val) or "")
        if sp:
            row["found_in"].append("s2")
            row["s2_citations"] = sp.get("citationCount")
            row["s2_influential_citations"] = sp.get("influentialCitationCount")
        row["verified"] = bool(row["found_in"])
        out.append(row)
    print(json.dumps({"results": out, "s2_error": s2_map.get("_error")}, ensure_ascii=False))


def cmd_author(args):
    """An author's works via OpenAlex. Accepts an ORCID, an OpenAlex A-id, or a name; with none, uses RESEARCH_ORCID from .env."""
    a = (args.author or os.environ.get("RESEARCH_ORCID", "")).strip()
    if not a:
        sys.exit("author needs an ORCID, an OpenAlex A-id or a name (or RESEARCH_ORCID in research-sources/.env)")
    if re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", a):
        aid = get("https://api.openalex.org/authors/orcid:" + a)["id"].rsplit("/", 1)[-1]
        cands = []
    elif re.fullmatch(r"A\d+", a):
        aid, cands = a, []
    else:
        found = get("https://api.openalex.org/authors?" + urllib.parse.urlencode({"search": a, "per-page": 5}))["results"]
        if not found:
            sys.exit(f"No OpenAlex author matches {a!r}")
        cands = [{"id": x["id"].rsplit("/", 1)[-1], "name": x.get("display_name"), "works": x.get("works_count"),
                  "institution": ((x.get("last_known_institutions") or [{}])[0] or {}).get("display_name")} for x in found]
        aid = cands[0]["id"]
    flt = f"author.id:{aid}" + (f",from_publication_date:{args.since}-01-01" if args.since else "")
    params = {"filter": flt, "per-page": args.limit, "select": OA_SELECT,
              "sort": "publication_date:desc" if args.sort == "recent" else "cited_by_count:desc"}
    data = get("https://api.openalex.org/works?" + urllib.parse.urlencode(params))
    print(json.dumps({"author_id": aid, "other_candidates": cands[1:], "total": (data.get("meta") or {}).get("count"),
                      "results": [oa_rec(w) for w in data.get("results", [])]}, ensure_ascii=False))


def cmd_similar(args):
    """Semantic Scholar recommendations for one paper."""
    kind, val = _ident(args.id)
    sid = _s2_id(kind, val)
    if not sid:
        sys.exit("similar needs a DOI, PMID, PMCID or arXiv id")
    data = get(f"https://api.semanticscholar.org/recommendations/v1/papers/forpaper/{urllib.parse.quote(sid, safe=':')}?"
               + urllib.parse.urlencode({"limit": args.limit, "from": args.pool,
                                         "fields": "title,year,venue,externalIds,abstract,citationCount,openAccessPdf,authors,url"}),
               headers=_s2_headers())
    out = []
    for p in data.get("recommendedPapers") or []:
        ids = p.get("externalIds") or {}
        out.append(rec("s2", p.get("title"), [a.get("name") for a in p.get("authors") or []], p.get("year"),
                       p.get("venue"), ids.get("DOI", ""), p.get("url"), p.get("abstract"),
                       p.get("citationCount"), (p.get("openAccessPdf") or {}).get("url")))
    print(json.dumps({"seed": sid, "results": out}, ensure_ascii=False))


def cmd_fulltext(args):
    """Open-access full text: Europe PMC (PMC articles) as plain text, else Unpaywall links."""
    kind, val = _ident(args.id)
    q = {"pmcid": f"PMCID:{val}", "pmid": f"EXT_ID:{val} AND SRC:MED", "doi": f'DOI:"{val}"'}.get(kind)
    hit = {}
    if q:
        res = get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
            {"query": q, "format": "json", "resultType": "lite"}))
        hit = ((res.get("resultList") or {}).get("result") or [{}])[0]
    pmcid = hit.get("pmcid")
    if pmcid:
        try:
            root = ET.fromstring(get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML", as_json=False))  # noqa: S314 - fixed HTTPS API hosts; expat >= 2.4.1 limits entity expansion
            sections = []
            for sec in root.iter("sec"):
                title = clean(sec.findtext("title") or "")
                text = " ".join(clean("".join(p.itertext())) for p in sec.findall("p"))
                if text:
                    sections.append({"section": title, "text": text})
            body = sum(len(x["text"]) for x in sections)
            if args.max_chars and body > args.max_chars:
                left, kept = args.max_chars, []
                for x in sections:
                    if left <= 0:
                        break
                    kept.append({"section": x["section"], "text": x["text"][:left]})
                    left -= len(x["text"])
                sections = kept
            print(json.dumps({"id": args.id, "source": "europepmc", "pmcid": pmcid, "title": hit.get("title"),
                              "chars": body, "truncated": bool(args.max_chars and body > args.max_chars),
                              "sections": sections}, ensure_ascii=False))
            return
        except urllib.error.HTTPError:
            pass  # in PMC but not open access: fall through to Unpaywall
    doi = val if kind == "doi" else hit.get("doi")
    if doi and EMAIL:
        d = get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(norm_doi(doi))}?email={urllib.parse.quote(EMAIL)}")
        best = d.get("best_oa_location") or {}
        print(json.dumps({"id": args.id, "source": "unpaywall", "is_oa": d.get("is_oa"),
                          "pdf": best.get("url_for_pdf"), "url": best.get("url"),
                          "note": "No PMC text; fetch the PDF/URL with WebFetch if needed."}, ensure_ascii=False))
    else:
        print(json.dumps({"id": args.id, "source": None, "note": "No open-access full text found."}))


def cmd_mesh(args):
    """Look up MeSH headings for a term (to build precise PubMed queries)."""
    ids = get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(
        _ncbi({"db": "mesh", "term": args.term, "retmax": args.limit, "retmode": "json"})))["esearchresult"]["idlist"]
    if not ids:
        print(json.dumps({"term": args.term, "results": []}))
        return
    summ = get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urllib.parse.urlencode(
        _ncbi({"db": "mesh", "id": ",".join(ids), "retmode": "json"})))["result"]
    out = []
    for i in ids:
        r = summ.get(i) or {}
        name = (r.get("ds_meshterms") or [""])[0]
        out.append({"heading": name, "scope_note": trim(r.get("ds_scopenote")),
                    "entry_terms": (r.get("ds_meshterms") or [])[1:8],
                    "pubmed_query": f'"{name}"[MeSH Terms]' if name else ""})
    print(json.dumps({"term": args.term, "results": out}, ensure_ascii=False))


def cmd_metrics(args):
    """NIH iCite citation metrics (RCR, percentile, citations) for PMIDs."""
    pmids = [i.split(":", 1)[-1] for i in args.pmids]
    data = get("https://icite.od.nih.gov/api/pubs?" + urllib.parse.urlencode({"pmids": ",".join(pmids)}))
    out = [{"pmid": d.get("pmid"), "title": d.get("title"), "year": d.get("year"),
            "citations": d.get("citation_count"), "rcr": d.get("relative_citation_ratio"),
            "nih_percentile": d.get("nih_percentile"), "is_clinical": d.get("is_clinical"),
            "cited_by_clinical": len(d.get("cited_by_clin") or [])} for d in data.get("data", [])]
    print(json.dumps({"results": out}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=15, help="results per source")
    s.add_argument("--since", type=int, default=None, help="earliest publication year")
    s.add_argument("--sort", choices=["relevance", "recent"], default="relevance", help="recent = newest first")
    s.add_argument("--days", type=int, default=None, help="only items from the last N days (overrides --since)")
    s.add_argument("--full", action="store_true", help="exact dates, pmid/pmcid/arxiv ids, all authors, long abstracts")
    s.add_argument("--sources", default="default", help="default | all | wide (default + eric,osf,core,scopus) | comma list of " + ",".join(ALL_SOURCES + EXTRA_SOURCES))
    c = sub.add_parser("chase")
    c.add_argument("id", help="DOI, arXiv id, or OpenAlex W-id")
    c.add_argument("--direction", choices=["both", "refs", "cited-by"], default="both")
    c.add_argument("--limit", type=int, default=20)
    t = sub.add_parser("trials")
    t.add_argument("query")
    t.add_argument("--limit", type=int, default=10)
    t.add_argument("--status", default=None, help="e.g. RECRUITING, COMPLETED")
    g = sub.add_parser("grants")
    g.add_argument("query")
    g.add_argument("--limit", type=int, default=10)
    g.add_argument("--since", type=int, default=None, help="earliest fiscal year")
    o = sub.add_parser("oa")
    o.add_argument("doi")
    sub.add_parser("status")
    kp = sub.add_parser("keep")
    kp.add_argument("ids", nargs="+", help="DOIs, PMID:..., PMC..., arXiv ids")
    kp.add_argument("--by", required=True, help="the skill that used it (e.g. my-feed), or chat")
    kp.add_argument("--why", required=True, help="cited | read | requested")
    kp.add_argument("--dry-run", action="store_true", help="build the Zotero item and print it; save nothing")
    lk = sub.add_parser("lookup")
    lk.add_argument("ids", nargs="+", help="DOIs, PMID:..., PMC..., arXiv ids, OpenAlex W-ids")
    au = sub.add_parser("author")
    au.add_argument("author", nargs="?", default="", help="ORCID, OpenAlex A-id, or name (default: RESEARCH_ORCID from .env)")
    au.add_argument("--limit", type=int, default=25)
    au.add_argument("--since", type=int, default=None)
    au.add_argument("--sort", choices=["recent", "cited"], default="recent")
    si = sub.add_parser("similar")
    si.add_argument("id")
    si.add_argument("--limit", type=int, default=10)
    si.add_argument("--pool", choices=["recent", "all-cs"], default="recent")
    ft = sub.add_parser("fulltext")
    ft.add_argument("id", help="PMCID, PMID or DOI")
    ft.add_argument("--max-chars", type=int, default=20000)
    me = sub.add_parser("mesh")
    me.add_argument("term")
    me.add_argument("--limit", type=int, default=5)
    mt = sub.add_parser("metrics")
    mt.add_argument("pmids", nargs="+")
    ap.add_argument("--no-cache", action="store_true", help="skip the 7-day response cache")
    args = ap.parse_args()
    global NO_CACHE, SORT, DAYS, FULL
    NO_CACHE = args.no_cache
    DAYS = getattr(args, "days", None) if args.cmd == "search" else None
    FULL = bool(getattr(args, "full", False)) if args.cmd == "search" else False
    SORT = getattr(args, "sort", "relevance") if args.cmd == "search" else "relevance"
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    {"search": cmd_search, "chase": cmd_chase, "trials": cmd_trials, "grants": cmd_grants,
     "oa": cmd_oa, "status": cmd_status, "lookup": cmd_lookup, "author": cmd_author, "keep": cmd_keep,
     "similar": cmd_similar, "fulltext": cmd_fulltext, "mesh": cmd_mesh, "metrics": cmd_metrics}[args.cmd](args)
    _prune_cache()


if __name__ == "__main__":
    main()
