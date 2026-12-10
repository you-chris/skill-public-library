"""Fetch a preview image for the news items that ask for one (image: "auto"). Free, no model.

Looks for the page's og:image, downloads it, shrinks it to a small JPEG and saves it next to the page.
Skips logos and tiny images. Papers never get one.
"""
import io
import re
import urllib.request
from pathlib import Path

from PIL import Image

from common import SSL_CTX, UA, http

MAX_BYTES = 6_000_000
MIN_WIDTH = 480
OG = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)(?::secure_url)?["\'][^>]*>', re.I)
CONTENT = re.compile(r'content=["\']([^"\']+)["\']', re.I)


def og_image_url(page_url):
    try:
        body = http(page_url, timeout=20, retries=0).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return ""
    for tag in OG.findall(body):
        m = CONTENT.search(tag)
        if m:
            u = m.group(1).replace("&amp;", "&")
            if u.startswith("//"):
                u = "https:" + u
            if u.startswith("http") and not re.search(r"logo|favicon|default-share|placeholder", u, re.I):
                return u
    return ""


def fetch_one(page_url, dest):
    """Returns (ok, note). Saves a JPEG at dest."""
    if "news.google.com" in page_url:
        return False, "google news redirect, no image"
    img_url = og_image_url(page_url)
    if not img_url:
        return False, "no og:image found"
    try:
        req = urllib.request.Request(img_url, headers={"User-Agent": UA, "Referer": ""})
        with urllib.request.urlopen(req, timeout=25, context=SSL_CTX) as resp:
            raw = resp.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return False, "image too large"
        im = Image.open(io.BytesIO(raw))
        if im.width < MIN_WIDTH:
            return False, f"too small ({im.width}px)"
        im = im.convert("RGB")
        im.thumbnail((720, 720))
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, "JPEG", quality=80, optimize=True)
        return True, f"{dest.stat().st_size // 1024} KB from {img_url[:70]}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:120]


def fetch_for(content, desk_dir):
    """Adds item['image_local'] for every item with image == 'auto'. Returns a list of notes."""
    notes = []
    for it in content["items"]:
        if it.get("image") != "auto" or it["kind"] == "papers":
            continue
        rel = f"img/{content['date']}/{it['id']}.jpg"
        if (Path(desk_dir) / rel).exists():          # already downloaded on an earlier build of this day
            it["image_local"] = rel
            notes.append(f"{it['id']}: reused")
            continue
        ok, note = fetch_one(it["url"], Path(desk_dir) / rel)
        notes.append(f"{it['id']}: {'ok' if ok else 'no image'} ({note})")
        if ok:
            it["image_local"] = rel
    return notes
