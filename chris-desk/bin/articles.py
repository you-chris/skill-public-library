"""Fetch the lead text of a news article from its publisher page, so Claude summarizes real text, not a headline.

Free, no model tokens. Google News redirect links are skipped (they need JavaScript to resolve).
Paywalled pages give whatever the publisher shows to anyone, which is often just the first paragraphs.
"""
import re
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup

from common import clean, http

BOILER = re.compile(r"cookie|subscribe|sign up|newsletter|all rights reserved|javascript|advertisement|privacy policy|log in", re.I)
MAX_CHARS = 900


def lead_text(url):
    """Returns (text, note). text is '' when nothing usable was found."""
    if not url or "news.google.com" in url:
        return "", "google-news link, not fetched"
    try:
        soup = BeautifulSoup(http(url, timeout=15, retries=0), "lxml")
    except Exception as exc:  # noqa: BLE001
        return "", f"{type(exc).__name__}"[:40]
    parts = []
    for sel in ('meta[property="og:description"]', 'meta[name="description"]'):
        m = soup.select_one(sel)
        if m and m.get("content"):
            parts.append(clean(m["content"]))
            break
    paras = [p.get_text(" ", strip=True) for p in soup.select("article p, main p, .entry-content p, p")]
    kept = [p for p in paras if len(p) >= 70 and not BOILER.search(p)]
    seen, body = set(), []
    for p in kept:
        if p not in seen and not any(p[:60] in s for s in parts):
            seen.add(p); body.append(p)
        if len(" ".join(body)) > MAX_CHARS:
            break
    text = " ".join(parts + body).strip()
    return text[:MAX_CHARS], "ok" if text else "no text"


def enrich(items):
    """Adds item['lead'] (and item['lead_note']) for each item, in parallel."""
    def one(it):
        t, note = lead_text(it.get("link") or it.get("url"))
        it["lead"], it["lead_note"] = t, note
        return it
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(one, items))
    return items
