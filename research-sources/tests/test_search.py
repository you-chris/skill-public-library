"""Unit tests for research-sources/bin/search.py. No network: `get` is replaced by fakes."""
import importlib.util
import io
import json
import os
import sys
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "search.py"


@pytest.fixture
def ss(tmp_path, monkeypatch):
    """A fresh copy of the module with keys cleared and the cache in a temp dir."""
    for k in ("RESEARCH_EMAIL", "RESEARCH_ORCID", "S2_API_KEY", "NCBI_API_KEY", "IEEE_API_KEY", "OPENALEX_API_KEY", "CORE_API_KEY", "SCOPUS_API_KEY"):
        monkeypatch.setenv(k, "")
    spec = importlib.util.spec_from_file_location("search_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "argv", ["search.py"])
    spec.loader.exec_module(mod)
    for k in ("RESEARCH_EMAIL", "RESEARCH_ORCID", "S2_API_KEY", "NCBI_API_KEY", "IEEE_API_KEY", "OPENALEX_API_KEY", "CORE_API_KEY", "SCOPUS_API_KEY"):
        monkeypatch.delenv(k, raising=False)  # ignore whatever the real .env loaded
    mod.EMAIL = ""
    mod.CACHE_DIR = str(tmp_path / "cache")
    mod.SORT = "relevance"
    mod.NO_CACHE = False
    return mod


def run(fn, **kw):
    buf = io.StringIO()
    with redirect_stdout(buf):
        fn(SimpleNamespace(**kw))
    return json.loads(buf.getvalue())


def paper(ss, source, title, doi="", year=2024, citations=None):
    return ss.rec(source, title, ["A One", "B Two"], year, "Venue", doi, "", "abstract", citations, "")


# ---------- identifiers ----------

@pytest.mark.parametrize("raw, expected", [
    ("10.1145/3544548.3581503", ("doi", "10.1145/3544548.3581503")),
    ("https://doi.org/10.1145/ABC", ("doi", "10.1145/abc")),
    ("PMID:23193287", ("pmid", "23193287")),
    ("23193287", ("pmid", "23193287")),
    ("PMC9575052", ("pmcid", "PMC9575052")),
    ("2401.01234v2", ("arxiv", "2401.01234")),
    ("arXiv:2401.01234", ("arxiv", "2401.01234")),
    ("W2741809807", ("openalex", "W2741809807")),
])
def test_ident(ss, raw, expected):
    assert ss._ident(raw) == expected


# ---------- merging and ranking ----------

def test_merge_dedups_by_doi_and_title(ss):
    a = [paper(ss, "openalex", "Agents in Labs", doi="10.1/x", citations=5)]
    b = [paper(ss, "crossref", "Agents in Labs", doi="10.1/X", citations=9),
         paper(ss, "crossref", "Something Else")]
    c = [paper(ss, "pubmed", "Agents  in labs!")]  # no DOI, same title
    merged = ss.merge([a, b, c])
    assert len(merged) == 2
    top = merged[0]
    assert top["sources"] == ["openalex", "crossref", "pubmed"]
    assert top["citations"] == 9


def test_recent_sort_drops_future_years(ss, monkeypatch):
    ss.SORT = "recent"
    fake = {"openalex": [paper(ss, "openalex", "Old", year=2019), paper(ss, "openalex", "Bogus", year=2116)],
            "crossref": [paper(ss, "crossref", "New", year=2025)]}
    monkeypatch.setattr(ss, "FETCHERS", {k: (lambda q, lim, since, k=k: fake[k]) for k in fake})
    out = run(ss.cmd_search, query="q", limit=5, since=None, sources="openalex,crossref")
    assert [r["title"] for r in out["results"]] == ["New", "Old"]


def test_failed_and_skipped_sources_do_not_stop_others(ss, monkeypatch):
    def boom(q, lim, since):
        raise RuntimeError("HTTP Error 500")

    def skip(q, lim, since):
        raise ss.SkipSource("no key")

    monkeypatch.setattr(ss, "FETCHERS", {"a": boom, "b": skip, "c": lambda q, lim, since: [paper(ss, "c", "Kept")]})
    out = run(ss.cmd_search, query="q", limit=5, since=None, sources="a,b,c")
    assert out["failed_sources"] == [{"source": "a", "error": "HTTP Error 500"}]
    assert out["skipped_sources"] == [{"source": "b", "reason": "no key"}]
    assert [r["title"] for r in out["results"]] == ["Kept"]


def test_default_sources_exclude_zotero(ss):
    assert "zotero" not in ss.DEFAULT_SOURCES
    assert "zotero" in ss.ALL_SOURCES


# ---------- keys, cache, limits ----------

def test_load_env_does_not_override_existing(ss, tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("S2_API_KEY=from_file\nNCBI_API_KEY=\n# IEEE_API_KEY=commented\n", encoding="utf-8")
    monkeypatch.setattr(ss.os.path, "join", lambda *p: str(env) if p[-1] == ".env" else os.path.join(*p))
    monkeypatch.setenv("S2_API_KEY", "already_set")
    ss._load_env()
    assert os.environ["S2_API_KEY"] == "already_set"
    assert not os.environ.get("NCBI_API_KEY")
    assert not os.environ.get("IEEE_API_KEY")


def test_cache_filename_never_contains_key(ss):
    path = ss._cache_path("https://x.org/api?apikey=SECRET123", None)
    assert "SECRET123" not in path


def test_cache_is_reused(ss, monkeypatch):
    calls = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            calls.append(1)
            return b'{"ok": 1}'

    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda *a, **k: Resp())
    assert ss.get("https://api.crossref.org/works?q=1") == {"ok": 1}
    assert ss.get("https://api.crossref.org/works?q=1") == {"ok": 1}
    assert len(calls) == 1


def test_ieee_skips_without_key(ss):
    with pytest.raises(ss.SkipSource):
        ss.ieee("vr", 5, None)


def test_ieee_daily_cap(ss, monkeypatch):
    monkeypatch.setattr(ss, "IEEE_DAILY_CAP", 2)
    ss._ieee_budget()
    ss._ieee_budget()
    with pytest.raises(ss.SkipSource):
        ss._ieee_budget()


def test_ieee_403_pauses_for_the_day_and_hides_key(ss, monkeypatch):
    monkeypatch.setenv("IEEE_API_KEY", "SECRETKEY")

    def refused(url, **k):
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(ss, "get", refused)
    with pytest.raises(RuntimeError) as err:
        ss.ieee("vr", 5, None)
    assert "SECRETKEY" not in str(err.value)
    with pytest.raises(ss.SkipSource):
        ss.ieee("vr", 5, None)


def test_s2_recent_is_skipped(ss):
    ss.SORT = "recent"
    with pytest.raises(ss.SkipSource):
        ss.s2("q", 5, None)


# ---------- lookup ----------

def test_lookup_verifies_real_and_flags_unknown(ss, monkeypatch):
    def fake_get(url, data=None, headers=None, **k):
        if "semanticscholar" in url:
            return [{"citationCount": 194, "influentialCitationCount": 7}, None]
        if "openalex" in url:
            if "10.9999" in url:
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            return {"id": "https://openalex.org/W1", "display_name": "Real Paper", "doi": "https://doi.org/10.1/real",
                    "publication_year": 2023, "cited_by_count": 298, "authorships": [], "is_retracted": False, "ids": {}}
        if "crossref" in url:
            if "10.9999" in url:
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            return {"message": {"title": ["Real Paper"], "type": "proceedings-article"}}
        raise AssertionError(url)

    monkeypatch.setattr(ss, "get", fake_get)
    out = run(ss.cmd_lookup, ids=["10.1/real", "10.9999/fake"])["results"]
    assert out[0]["verified"] and out[0]["found_in"] == ["openalex", "crossref", "s2"]
    assert out[0]["citations"] == 298 and out[0]["s2_citations"] == 194
    assert out[0]["is_retracted"] is False
    assert not out[1]["verified"] and out[1]["found_in"] == []


# ---------- --days / --full ----------

def test_default_output_has_no_full_fields(ss):
    r = paper(ss, "openalex", "T", doi="10.1/x")
    assert "date" not in r and "pmid" not in r


def test_full_mode_keeps_ids_authors_and_long_abstract(ss):
    ss.FULL = True
    r = ss.rec("europepmc", "T", ["A", "B", "C", "D", "E"], 2026, "V", "10.1/x", "", "word " * 1000, None, "",
               date="2026-12-01", pmid="123", pmcid="")
    assert r["date"] == "2026-12-01" and r["pmid"] == "123" and "pmcid" not in r
    assert len(r["authors"]) == 5
    assert len(r["abstract"]) > ss.ABSTRACT_CHARS


def test_days_window(ss, monkeypatch):
    monkeypatch.setattr(ss.time, "time", lambda: 1_800_000_000)  # 2027-01-15
    ss.DAYS = 14
    assert ss.since_date(2010) == "2027-01-01"
    assert ss.in_window("2027-01-10")
    assert not ss.in_window("2026-12-20")
    assert ss.in_window("")  # undated items are kept
    ss.DAYS = None
    assert ss.since_date(2020) == "2020-01-01" and ss.since_date(None) is None


def test_recent_and_days_searches_use_short_cache(ss, monkeypatch, tmp_path):
    url = "https://export.arxiv.org/api/query?x=1"
    path = ss._cache_path(url, None)
    os.makedirs(os.path.dirname(path))
    with open(path, "wb") as f:
        f.write(b'{"cached": 1}')
    old = ss.time.time() - 12 * 3600  # 12 hours old
    os.utime(path, (old, old))
    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    assert ss.get(url) == {"cached": 1}  # 7-day cache: still fresh
    ss.SORT = "recent"
    with pytest.raises(AssertionError):
        ss.get(url)  # 6-hour cache: stale, so it fetches


# ---------- pacing and backoff (rate limits we agreed to) ----------

class FakeClock:
    def __init__(self, start=1_000_000.0):
        self.now, self.slept = start, []

    def time(self):
        return self.now

    def sleep(self, s):
        self.slept.append(round(s, 3))
        self.now += s


@pytest.fixture
def clock(ss, monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(ss.time, "time", c.time)
    monkeypatch.setattr(ss.time, "sleep", c.sleep)
    return c


@pytest.mark.parametrize("host, gap", [("api.semanticscholar.org", 1.6), ("export.arxiv.org", 3.0),
                                       ("api.reporter.nih.gov", 1.1), ("ieeexploreapi.ieee.org", 0.15)])
def test_pace_spaces_calls_to_the_published_limit(ss, clock, host, gap):
    ss._pace(host)
    ss._pace(host)
    ss._pace(host)
    assert clock.slept == [gap, gap]


def test_pace_is_shared_across_runs(ss, clock):
    """A second run of the script (fresh module state) still waits for the first run's last call."""
    ss._pace("api.semanticscholar.org")
    ss._pace_lock = type(ss._pace_lock)()  # new in-memory lock, as in a new process
    clock.now += 0.4
    ss._pace("api.semanticscholar.org")
    assert clock.slept == [pytest.approx(1.2)]


def test_pace_ignores_hosts_without_limits(ss, clock):
    ss._pace("localhost")
    ss._pace("localhost")
    assert clock.slept == []


def test_stale_lock_from_a_crashed_run_is_cleared(ss, clock):
    _, lock = ss._pace_paths("api.openalex.org")
    open(lock, "w").close()
    os.utime(lock, (clock.now - 60, clock.now - 60))
    ss._pace("api.openalex.org")  # would hang forever if the stale lock were honored
    assert not os.path.exists(lock)


def test_every_api_host_in_the_code_has_a_pace():
    import re
    hosts = set(re.findall(r"https://([a-z0-9.-]+)/", SCRIPT.read_text(encoding="utf-8")))
    hosts -= {"doi.org", "pubmed.ncbi.nlm.nih.gov", "arxiv.org", "clinicaltrials.gov",
              "x.org", "www.semanticscholar.org", "developer.ieee.org", "openalex.org", "dx.doi.org",
              "eric.ed.gov", "files.eric.ed.gov", "core.ac.uk", "www.scopus.com"}  # link targets only, never called
    spec = importlib.util.spec_from_file_location("pace_check", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hosts <= set(mod._PACE), hosts - set(mod._PACE)


def test_429_backs_off_2_4_8_then_gives_up(ss, clock, monkeypatch):
    calls = []

    def always_429(req, **k):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(ss.urllib.request, "urlopen", always_429)
    with pytest.raises(urllib.error.HTTPError):
        ss.get("https://api.crossref.org/works?q=x")
    assert len(calls) == 4
    backoffs = [s for s in clock.slept if s >= 2]
    assert backoffs == [2, 4, 8]


def test_other_http_errors_are_not_retried(ss, clock, monkeypatch):
    calls = []

    def not_found(req, **k):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)

    monkeypatch.setattr(ss.urllib.request, "urlopen", not_found)
    with pytest.raises(urllib.error.HTTPError):
        ss.get("https://api.crossref.org/works/10.1/none")
    assert len(calls) == 1


@pytest.mark.parametrize("url, key", [
    ("https://api.openalex.org/works?search=agents&per-page=5", "api.openalex.org#search"),
    ("https://api.openalex.org/works?filter=title_and_abstract.search:agents,to_publication_date:2026-01-01", "api.openalex.org#search"),
    ("https://api.openalex.org/works/doi:10.1/x?select=id", "api.openalex.org"),
    ("https://api.crossref.org/works?query=agents&rows=5", "api.crossref.org#search"),
    ("https://api.crossref.org/works/10.1/x", "api.crossref.org"),
    ("https://export.arxiv.org/api/query?search_query=x", "export.arxiv.org"),
])
def test_search_queries_use_the_stricter_bucket(ss, url, key):
    assert ss._pace_key(url) == key
    assert key in ss._PACE


def test_ieee_responses_are_never_cached(ss, monkeypatch, clock):
    calls = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            calls.append(1)
            return b'{"articles": []}'

    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda *a, **k: Resp())
    url = "https://ieeexploreapi.ieee.org/api/v1/search/articles?querytext=vr"
    ss.get(url)
    ss.get(url)
    assert len(calls) == 2
    assert not os.path.exists(ss._cache_path(url, None))


# ---------- keep (Zotero) ----------

CROSSREF_CHI = {"message": {"type": "proceedings-article", "title": ["Agents in Labs"],
                            "author": [{"given": "Ada", "family": "One"}, {"given": "Bo", "family": "Two"}],
                            "issued": {"date-parts": [[2023, 4, 19]]}, "container-title": ["Proc. CHI"],
                            "abstract": "<jats:p>An abstract.</jats:p>", "page": "1-10"}}


@pytest.fixture
def zot(ss, monkeypatch, tmp_path):
    """Fake APIs plus a fake Zotero desktop; records what would be sent to Zotero."""
    state = {"open": True, "library": set(), "posts": [], "collections": [{"id": "L1", "name": "My Library"},
                                                                          {"id": "C7", "name": "Research-Source Skill"}]}
    monkeypatch.setattr(ss, "KEEP_QUEUE", str(tmp_path / "keep_queue.jsonl"))
    ss.EMAIL = "x@example.org"

    def fake_get(url, **k):
        if url.startswith("http://127.0.0.1"):
            if not state["open"]:
                raise urllib.error.URLError("refused")
            return [{"data": {"DOI": d}} for d in state["library"] if d in url]
        if "api.crossref.org/works/10.1/chi" in url:
            return CROSSREF_CHI
        if "api.crossref.org" in url:
            raise urllib.error.HTTPError(url, 404, "nf", {}, None)
        if "unpaywall" in url:
            return {"best_oa_location": {"url_for_pdf": "https://example.org/chi.pdf"}}
        if "openalex" in url and "abstract" in url:
            return {"abstract_inverted_index": None}
        if "openalex" in url:
            return {"display_name": "A Preprint", "authorships": [{"author": {"display_name": "Cy Three"}}],
                    "publication_date": "2024-01-10", "type": "preprint", "primary_location": {}}
        raise AssertionError(url)

    def fake_zotero(path, payload):
        if not state["open"]:
            raise ss.ZoteroClosed("refused")
        state["posts"].append((path, payload))
        if path == "/connector/getSelectedCollection":
            return {"targets": state["collections"]}
        if path == "/connector/saveItems":
            state["library"].update(i["DOI"] for i in payload["items"])
        return {}

    state["pdfs"] = {"https://example.org/chi.pdf": b"%PDF-1.7 chi", "https://arxiv.org/pdf/2401.00001": b"%PDF-1.5 ax"}
    state["attached"] = []

    def fake_save_attachment(session, parent_id, att, body):
        state["attached"].append((parent_id, att["url"], body))
        return True

    monkeypatch.setattr(ss, "get", fake_get)
    monkeypatch.setattr(ss, "_zotero", fake_zotero)
    monkeypatch.setattr(ss, "_download_pdf", lambda url: state["pdfs"].get(url))
    monkeypatch.setattr(ss, "_save_attachment", fake_save_attachment)
    return state


def keep(ss, ids, **kw):
    return run(ss.cmd_keep, ids=ids, by=kw.get("by", "my-feed"), why=kw.get("why", "cited"), dry_run=kw.get("dry_run", False))


def test_keep_saves_tagged_item_with_pdf_into_claude_finds(ss, zot):
    out = keep(ss, ["10.1/chi"])
    assert out["results"][0]["status"] == "added" and out["results"][0]["collection"] == "Research-Source Skill"
    saved = next(p for path, p in zot["posts"] if path == "/connector/saveItems")["items"][0]
    assert saved["itemType"] == "conferencePaper" and saved["proceedingsTitle"] == "Proc. CHI"
    assert saved["creators"][0] == {"firstName": "Ada", "lastName": "One", "creatorType": "author"}
    assert saved["date"] == "2023-04-19" and saved["abstractNote"] == "An abstract."
    assert {"tag": "claude-find"} in saved["tags"] and {"tag": "found-by:my-feed"} in saved["tags"]
    assert "my-feed" in saved["extra"] and "cited" in saved["extra"]
    assert saved["attachments"][0]["url"] == "https://example.org/chi.pdf"
    update = next(p for path, p in zot["posts"] if path == "/connector/updateSession")
    assert update["target"] == "C7"
    assert zot["attached"] == [("rs0", "https://example.org/chi.pdf", b"%PDF-1.7 chi")] and out["results"][0]["pdf"]


def test_keep_reports_no_pdf_when_the_download_is_not_a_pdf(ss, zot):
    zot["pdfs"] = {}  # e.g. a landing page or bot check came back instead of a PDF
    out = keep(ss, ["10.1/chi"])
    assert out["results"][0]["status"] == "added" and out["results"][0]["pdf"] is False
    assert zot["attached"] == []


def test_download_pdf_rejects_non_pdf_bodies(ss, monkeypatch):
    class Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return self.body[:n]

    monkeypatch.setattr(ss, "_pace", lambda host: None)
    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda req, timeout: Resp(b"<html>check</html>"))
    assert ss._download_pdf("https://example.org/x.pdf") is None
    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda req, timeout: Resp(b"%PDF-1.4 ok"))
    assert ss._download_pdf("https://example.org/x.pdf") == b"%PDF-1.4 ok"


def test_keep_skips_papers_already_in_zotero(ss, zot):
    zot["library"].add("10.1/chi")
    out = keep(ss, ["10.1/chi"])
    assert out["results"][0]["status"] == "already in Zotero"
    assert not any(path == "/connector/saveItems" for path, _ in zot["posts"])


def test_keep_queues_when_zotero_is_closed_then_flushes(ss, zot):
    zot["open"] = False
    out = keep(ss, ["10.1/chi", "10.1/chi"])
    assert out["queued"] == 1 and out["results"][0]["status"] == "queued"
    zot["open"] = True
    out = keep(ss, ["10.48550/arxiv.2401.00001"], by="backburner-research", why="read")
    statuses = {r["doi"]: r["status"] for r in out["results"]}
    assert statuses == {"10.1/chi": "added", "10.48550/arxiv.2401.00001": "added"}
    assert out["queued"] == 0 and not os.path.exists(ss.KEEP_QUEUE)


def test_keep_falls_back_to_openalex_for_non_crossref_dois(ss, zot):
    keep(ss, ["10.48550/arxiv.2401.00001"], why="read")
    saved = next(p for path, p in zot["posts"] if path == "/connector/saveItems")["items"][0]
    assert saved["itemType"] == "preprint" and saved["repository"] == "arXiv"
    assert saved["attachments"][0]["url"] == "https://arxiv.org/pdf/2401.00001"


def test_keep_without_collection_saves_to_library_root(ss, zot):
    zot["collections"] = [{"id": "L1", "name": "My Library"}]
    out = keep(ss, ["10.1/chi"])
    assert out["results"][0]["collection"].startswith("library root")
    assert not any(path == "/connector/updateSession" for path, _ in zot["posts"])


def test_keep_dry_run_saves_nothing(ss, zot):
    out = keep(ss, ["10.1/chi"], dry_run=True)
    assert out["results"][0]["status"] == "dry run" and out["results"][0]["item"]["title"] == "Agents in Labs"
    assert zot["posts"] == [] and not os.path.exists(ss.KEEP_QUEUE)


def test_keep_rejects_unknown_reason(ss, zot):
    with pytest.raises(SystemExit):
        keep(ss, ["10.1/chi"], why="saw-it")


def test_prune_cache_deletes_oldest_and_keeps_pace_files(ss, monkeypatch):
    monkeypatch.setattr(ss, "CACHE_MAX_MB", 0.001)  # about 1 KB
    os.makedirs(os.path.join(ss.CACHE_DIR, "ab"))
    os.makedirs(os.path.join(ss.CACHE_DIR, "pace"))
    for i, age in enumerate((300, 200, 100)):
        path = os.path.join(ss.CACHE_DIR, "ab", f"f{i}")
        with open(path, "wb") as f:
            f.write(b"x" * 600)
        os.utime(path, (ss.time.time() - age, ss.time.time() - age))
    pace = os.path.join(ss.CACHE_DIR, "pace", "h.last")
    with open(pace, "w") as f:
        f.write("1")
    ss._prune_cache()
    assert sorted(os.listdir(os.path.join(ss.CACHE_DIR, "ab"))) == ["f2"]
    assert os.path.exists(pace)


# ---------- extra sources: eric, osf, core, scopus ----------

def test_and_query(ss):
    assert ss._and_query("perspective taking in empathy") == "perspective AND taking AND empathy"
    assert ss._and_query('"perspective taking" OR empathy') == '"perspective taking" OR empathy'


def test_eric(ss, monkeypatch):
    seen = {}

    def fake(url, **kw):
        seen["url"] = url
        return {"response": {"docs": [{"id": "EJ1", "title": "Empathy in class", "author": ["Doe, J."],
                                       "publicationdateyear": 2021, "source": "J Ed", "description": "x",
                                       "url": "https://doi.org/10.1/ABC", "e_fulltextauth": 1}]}}
    monkeypatch.setattr(ss, "get", fake)
    out = ss.eric("empathy class", 5, 2020)
    assert "empathy+AND+class" in seen["url"] and "publicationdateyear" in seen["url"]
    assert out[0]["doi"] == "10.1/abc" and out[0]["url"] == "https://eric.ed.gov/?id=EJ1"
    assert out[0]["oa_pdf"].endswith("EJ1.pdf") and out[0]["sources"] == ["eric"]


def test_osf(ss, monkeypatch):
    card = {"@id": "https://osf.io/abc", "title": [{"@value": "Perspective taking"}],
            "creator": [{"name": [{"@value": "Ann Lee"}]}], "datePublished": [{"@value": "2022-05-01"}],
            "identifier": [{"@value": "https://osf.io/abc"}, {"@value": "https://doi.org/10.31234/osf.io/abc"}],
            "publisher": [{"name": [{"@value": "PsyArXiv"}]}], "description": [{"@value": "d"}]}
    old = dict(card, datePublished=[{"@value": "2010-01-01"}], **{"@id": "https://osf.io/old"})
    monkeypatch.setattr(ss, "get", lambda url, **kw: {"data": [card, old]})
    out = ss.osf("perspective taking", 5, 2015)
    assert len(out) == 1 and out[0]["doi"] == "10.31234/osf.io/abc" and out[0]["venue"] == "PsyArXiv"


def test_core_skips_without_key(ss):
    with pytest.raises(ss.SkipSource):
        ss.core("x", 5, None)


def test_core_parses(ss, monkeypatch):
    monkeypatch.setenv("CORE_API_KEY", "k")
    seen = {}

    def fake(url, headers=None, **kw):
        seen["auth"] = headers["Authorization"]
        return {"results": [{"id": 7, "title": "A thesis", "authors": [{"name": "Kim"}], "yearPublished": 2019,
                             "doi": "10.2/X", "abstract": "a", "downloadUrl": "https://core.ac.uk/7.pdf"}]}
    monkeypatch.setattr(ss, "get", fake)
    out = ss.core("thesis", 5, None)
    assert seen["auth"] == "Bearer k" and out[0]["oa_pdf"] == "https://core.ac.uk/7.pdf"
    assert out[0]["url"] == "https://core.ac.uk/works/7"


def test_wide_sources(ss, monkeypatch):
    names = []
    monkeypatch.setattr(ss, "FETCHERS", {k: (lambda q, lim, since, k=k: names.append(k) or [])
                                          for k in ss.DEFAULT_SOURCES + ss.EXTRA_SOURCES})
    run(ss.cmd_search, query="x", limit=5, since=None, sources="default")
    assert set(names) == set(ss.DEFAULT_SOURCES)
    names.clear()
    run(ss.cmd_search, query="x", limit=5, since=None, sources="wide")
    assert set(names) == set(ss.DEFAULT_SOURCES + ss.EXTRA_SOURCES)


def test_scopus_query(ss):
    assert ss.scopus_query("chatbot for empathy") == "TITLE-ABS-KEY(chatbot AND empathy)"
    assert ss.scopus_query('TITLE("perspective taking") AND PUBYEAR > 2019') == 'TITLE("perspective taking") AND PUBYEAR > 2019'


def test_scopus_skips_without_key(ss):
    with pytest.raises(ss.SkipSource):
        ss.scopus("x", 5, None)


def test_scopus_pages_and_never_caches(ss, monkeypatch):
    monkeypatch.setenv("SCOPUS_API_KEY", "k")
    calls = []

    def entry(i):
        return {"dc:title": f"Paper {i}", "dc:identifier": f"SCOPUS_ID:{i}", "eid": f"2-s2.0-{i}",
                "prism:coverDate": "2024-05-01", "prism:publicationName": "J", "prism:doi": f"10.9/{i}",
                "citedby-count": "3", "author": [{"authname": "Lee A."}], "dc:description": "abs"}

    def fake(url, headers=None, store=True, **kw):
        calls.append(url)
        assert store is False and headers["X-ELS-APIKey"] == "k"
        start = int(re.search(r"start=(\d+)", url).group(1))
        n = 25 if start == 0 else 5
        return {"search-results": {"entry": [entry(start + i) for i in range(n)]}}
    import re
    monkeypatch.setattr(ss, "get", fake)
    out = ss.scopus("chatbot", 40, 2020)
    assert len(out) == 30 and len(calls) == 2  # second page came back short, so paging stopped
    assert "count=25" in calls[0] and "start=25" in calls[1] and "count=15" in calls[1]
    assert "date=2020-" in calls[0] and "sort=relevancy" in calls[0]
    assert out[0]["citations"] == 3 and out[0]["doi"] == "10.9/0" and out[0]["sources"] == ["scopus"]


def test_scopus_off_network_is_a_skip(ss, monkeypatch):
    monkeypatch.setenv("SCOPUS_API_KEY", "k")

    def fake(url, **kw):
        raise urllib.error.HTTPError(url, 401, "no", {}, None)
    monkeypatch.setattr(ss, "get", fake)
    with pytest.raises(ss.SkipSource):
        ss.scopus("x", 5, None)


# ---------- author: default ORCID from .env ----------

def test_author_uses_research_orcid_when_no_argument(ss, monkeypatch):
    monkeypatch.setenv("RESEARCH_ORCID", "0000-0001-2345-678X")
    seen = []

    def fake_get(url, *a, **k):
        seen.append(url)
        if "authors/orcid:" in url:
            return {"id": "https://openalex.org/A123"}
        return {"meta": {"count": 0}, "results": []}

    monkeypatch.setattr(ss, "get", fake_get)
    out = run(ss.cmd_author, author="", limit=5, since=None, sort="recent")
    assert out["author_id"] == "A123"
    assert any("orcid:0000-0001-2345-678X" in u for u in seen)


def test_author_without_argument_or_orcid_exits(ss):
    with pytest.raises(SystemExit):
        run(ss.cmd_author, author="", limit=5, since=None, sort="recent")
