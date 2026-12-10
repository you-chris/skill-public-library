"""Shared helpers for the desk pipeline (stdlib only, plus optional certifi)."""
import html
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).parent  # code and config (profile.json, queries.json, sources.json, template/)

DEFAULT_CONFIG = {
    "deskName": "My desk",            # wordmark and page title
    "dataDir": "~/chris-desk-data",   # work/, out/ and .cache/ (outside git); CHRIS_DESK_DATA overrides
    "outputDir": None,                # where finished pages go; default <dataDir>/pages
    "vaultPath": None,                # optional Obsidian vault; the folders below are relative to it
    "contextsFolder": None,           # optional: project notes the scorer reads instead of the profile text
    "literaturePapersFolder": None,   # optional: papers already in your library are never offered
    "sessionLogsFolder": None,        # optional: counts recent mentions per project for a score bonus
    "todoFolder": None,               # optional: newest "*To-Do.md" there also counts toward project activity
    "oldBriefDir": None,              # optional: older pages and .news_state.json kept for dedupe and "Go to day"
    "oldIndexFile": None,             # optional: an older paper index file (vault-relative or absolute)
    "modelCacheDir": "~/.cache/chris-desk/models",
    "researchSourcesScript": None,    # default: the research-sources skill next to this one
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    path = ROOT / "personal-config.json"
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8-sig")))
    return cfg


CONFIG = load_config()


def config_path(key, base=None):
    """A configured path with ~ expanded; relative values resolve against base (the vault) when given. None if unset."""
    value = CONFIG.get(key)
    if not value:
        return None
    path = Path(os.path.expanduser(str(value)))
    if not path.is_absolute() and base is not None:
        path = Path(base) / path
    return path


def vault_path(key):
    """A vault-relative folder from the config, or None when the vault or the folder is not configured."""
    value = CONFIG.get(key)
    if not value:
        return None
    path = Path(os.path.expanduser(str(value)))
    vault = config_path("vaultPath")
    return path if path.is_absolute() else (vault / path if vault else None)


def load_json_config(name):
    """name.json, or personal-name.json beside it when that exists (your own steering files, never synced)."""
    personal = ROOT / f"personal-{name}.json"
    return json.loads((personal if personal.exists() else ROOT / f"{name}.json").read_text(encoding="utf-8"))


# Generated files (out/, work/, .cache/) stay outside git; CHRIS_DESK_DATA overrides the config.
DATA = Path(os.path.expanduser(os.environ.get("CHRIS_DESK_DATA") or CONFIG["dataDir"]))
RESEARCH_SOURCES = str(config_path("researchSourcesScript") or ROOT.parent.parent / "research-sources" / "bin" / "search.py")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()


def http(url, timeout=25, headers=None, retries=1):
    """GET and return bytes. Retries once on 429/5xx."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503) or attempt == retries:
                raise
            time.sleep(3 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, ConnectionError):
            # DNS blips, handshake timeouts and resets are usually momentary
            if attempt == retries:
                raise
            time.sleep(2.5 * (attempt + 1))


def http_json(url, **kw):
    return json.loads(http(url, **kw))


def clean(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return " ".join(text.split())


def norm_title(title):
    title = re.sub(r"^opinion\s*[|:]\s*", "", (title or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", title).strip()


def norm_url(url):
    url = (url or "").strip().lower()
    url = re.sub(r"[?#].*$", "", url)
    return url.rstrip("/")


def parse_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            m = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
            if not m:
                return None
            dt = datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_feed(xml_bytes):
    """RSS 2.0, RSS 1.0 (RDF) and Atom, in one pass. Returns title/link/published/summary."""
    try:
        root = ET.fromstring(xml_bytes)  # noqa: S314 - Python's expat (>= 2.4.1) blocks entity-expansion attacks; no external entities
    except ET.ParseError:
        # some publishers leave HTML entities (&nbsp;) in the XML; escape every bare ampersand and parse again
        fixed = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", xml_bytes.decode("utf-8", "replace"))
        root = ET.fromstring(fixed.encode("utf-8"))  # noqa: S314 - Python's expat (>= 2.4.1) blocks entity-expansion attacks; no external entities
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        d = {}
        for ch in el:
            name = _local(ch.tag)
            if name == "title" and "title" not in d:
                d["title"] = clean("".join(ch.itertext()))
            elif name == "link" and "link" not in d:
                d["link"] = (ch.get("href") or (ch.text or "")).strip()
            elif name in ("pubDate", "published", "updated", "date") and "published" not in d:
                d["published"] = (ch.text or "").strip()
            elif name in ("description", "summary", "encoded", "content") and "summary" not in d:
                d["summary"] = clean("".join(ch.itertext()))[:900]
        if d.get("title"):
            items.append({"title": d["title"], "link": d.get("link", ""), "published": d.get("published", ""),
                          "summary": d.get("summary", "")})
    return items
