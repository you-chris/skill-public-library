"""Stage 3: turn content.json into the page. No model, no network.

    render_page(content, desk_dir)  ->  writes YYYY-MM-DD.html, desk.css, desk.js, updates archive.js and days.js
"""
import html
import shutil
from datetime import datetime
from pathlib import Path

import chartlib
import desk_io
from common import CONFIG, ROOT

E = html.escape
KIND_ORDER = ["papers", "tech", "acad"]
KIND_TITLE = {"papers": "Papers", "tech": "Tech", "acad": "Academy"}
KIND_TONE = {"papers": "tone-papers", "tech": "tone-tech", "acad": "tone-acad"}
NUM = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}
FONT_LINK = ("https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400..900;1,9..144,400..900"
             "&family=DM+Sans:opsz,wght@9..40,400..700&family=DM+Serif+Display:ital@0;1&family=Young+Serif"
             "&family=Bricolage+Grotesque:opsz,wght@12..96,400..800&family=Inter:wght@400..700&display=swap")


def _today_phrase(n):
    return f"{NUM.get(n, str(n))} today"


def _search_text(it, date):
    dt = datetime.strptime(date, "%Y-%m-%d")
    parts = [it["title"], it["takeaway"], it.get("byline", ""), " ".join(it.get("tags", [])), " ".join(it.get("projects", [])),
             it.get("source_label", ""), it["top"]["left"], date, dt.strftime("%b %d").lstrip("0").lower(), dt.strftime("%A %B").lower()]
    return E(" ".join(parts).lower(), quote=True)


def _glance(it):
    cells = "".join(f"<div><small>{E(a)}</small><b>{E(b)}</b></div>" for a, b in it["glance"])
    out = f'<div class="glance"><div class="cells">{cells}</div>'
    ch = it.get("chart")
    if ch:
        out += (f'<div class="result">{chartlib.render(ch["spec"])}<div><small>{E(ch["label"])}</small>'
                f'<p>{E(ch["caption"])}</p></div></div>')
    return out + "</div>"


def _details(it):
    out = ""
    for sec in it["details"]:
        out += f"<h4>{E(sec['h'])}</h4>"
        for p in sec["paras"]:
            out += f"<p>{E(p)}</p>"
    out += f'<h4>Why it matters to you</h4><p class="why">{E(it["why"])}</p>'
    chips = "".join(f'<span class="chip{" proj" if c in it.get("projects", []) else ""}">{E(c)}</span>' for c in it.get("chips", []))
    out += f'<div class="dfoot">{chips}<a href="{E(it["source_url"])}">{E(it.get("source_long") or it["source_label"])} &#8599;</a></div>'
    return f'<div class="xp"><div class="xin">{out}</div></div>'


def _card(it, date):
    media = ""
    if it.get("image_local"):
        media = f'<div class="media"><img src="{E(it["image_local"])}" alt="" loading="lazy"></div>'
    flag = f'<span class="flag">{E(it["top"]["flag"])}</span>' if it["top"].get("flag") else ""
    return (f'<article id="c-{E(it["id"])}" class="card{" has-media" if media else ""}" data-k="{it["kind"]}" data-d="{date}" '
            f'data-t="{_search_text(it, date)}">{media}<div class="main">'
            f'<div class="toprow"><div class="kick">{E(it["top"]["left"])} <em>{E(it["top"]["date"])}</em>{flag}</div>'
            f'<div class="acts"><button class="more" aria-expanded="false">Details +</button>'
            f'<a class="src" href="{E(it["source_url"])}">{E(it["source_label"])} &#8599;</a></div></div>'
            f'<h3><a href="{E(it["url"])}">{E(it["title"])}</a></h3>'
            f'<div class="by">{E(it.get("byline", ""))}</div>'
            f'<div class="take"><span>Takeaway</span><p>{E(it["takeaway"])}</p></div>'
            f'<p class="sum">{E(it["summary"])}</p>'
            f'<p class="fy"><b>For you</b>{E(it["for_you"])}</p>'
            f'{_glance(it)}{_details(it)}</div></article>')


def _brief(content, kinds):
    cols = ""
    for k in kinds:
        b = content["brief"][k]
        lis = ""
        for n, li in enumerate(b["items"], 1):
            num = f' data-n="{n}"' if k == "tech" else ""
            tag = f'<div class="tag">{E(li["tag"])}</div>' if li.get("tag") else ""
            lis += f'<li{num} data-go="c-{E(li["go"])}"><b>{E(li["head"])}</b><span>{E(li["line"])}</span>{tag}</li>'
        net = f'<div class="net"><em>Net</em>{E(b["net"])}</div>' if b.get("net") else ""
        cnt = len([i for i in content["items"] if i["kind"] == k])
        cols += (f'<div class="bcol b-{k if k != "acad" else "acad"} {KIND_TONE[k]}"><h5 data-sec="{k}">{KIND_TITLE[k]} <span>{_today_phrase(cnt)}</span></h5>'
                 f'<div class="squig"></div><ul>{lis}</ul>{net}</div>')
    return f'<div class="brief" id="brief" style="--cols:{len(kinds)}">{cols}</div>'


def build_html(content):
    date = content["date"]
    dt = datetime.strptime(date, "%Y-%m-%d")
    items = content["items"]
    kinds = [k for k in KIND_ORDER if any(i["kind"] == k for i in items)]
    words = sum(len((i["takeaway"] + " " + i["summary"] + " " + i["for_you"]).split()) for i in items)
    minutes = max(2, round(words / 190))
    dateline = f'{dt.strftime("%A, %B")} {dt.day}, {dt.year} · {len(items)} items · about {minutes} minutes'.upper()
    sections = ""
    for k in kinds:
        its = [i for i in items if i["kind"] == k]
        small = _today_phrase(len(its)) if k != "acad" else "Journals, institutions, funders. " + _today_phrase(len(its))
        sections += (f'\n  <section class="sec {KIND_TONE[k]}" data-sec="{k}"><div class="sec-top"><h2>{KIND_TITLE[k]}</h2><small>{small}</small></div>'
                     f'<div class="squig"></div></section>\n  <div class="list {KIND_TONE[k]}">' + "".join(_card(i, date) for i in its) + "</div>")
    meta = content.get("meta", {})
    scanned = f'{meta.get("scanned", "?")} scanned, {len(items)} shown'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{E(CONFIG["deskName"])}, {dt.strftime("%b")} {dt.day}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="{FONT_LINK}" rel="stylesheet">
<link rel="stylesheet" href="desk.css">
</head>
<body data-date="{date}">
<header class="mast">
  <div class="wordmark">{E(CONFIG["deskName"])}</div>
  <div class="dateline" id="dateline">{E(dateline)}</div>
  <div class="nav" id="nav">
    <button class="pill on" data-f="all">Today</button>
    {"".join(f'<button class="pill" data-f="{k}">{KIND_TITLE[k]}</button>' for k in kinds)}
  </div>
  <div class="daysrow" id="daysrow">Past days</div>
  <div class="searchrow">
    <span class="scope">Search every day and every section</span>
    <input type="text" id="q" placeholder="Title, term, project, or a date like oct 20" aria-label="Search">
    <label class="goto">Go to day <input type="date" id="d" aria-label="Go to a day"></label>
    <span id="dayMsg" class="hidden"></span>
    <button id="clr" class="pill small">Clear</button>
  </div>
  {_brief(content, kinds)}
</header>
<div class="outline"><div class="panel"><div class="panel-in" id="main">{sections}
  <section class="sec arch hidden" id="archSec"><div class="sec-top"><h2>Past days</h2><small id="archNote"></small></div><div class="squig"></div><div id="archList"></div></section>
  <div class="empty hidden" id="empty">No items match.</div>
</div></div></div>
<footer>
  <span>Generated {E(content.get("generated", ""))} &middot; {E(scanned)} &middot; images fetched only for the items shown</span>
  <span>Written in plain technical English: short sentences, one idea each, terms defined once.</span>
  <label>Typeface
    <select id="font">
      <option value="fraunces">Fraunces + DM Sans</option>
      <option value="dmserif">DM Serif Display + DM Sans</option>
      <option value="young">Young Serif + Inter</option>
      <option value="bric">Bricolage Grotesque + Inter</option>
      <option value="georgia">Georgia + system (no download)</option>
    </select>
  </label>
</footer>
<script src="archive.js"></script>
<script src="days.js"></script>
<script src="desk.js"></script>
</body>
</html>
'''


def render_page(content, desk_dir=desk_io.DESK_DIR):
    desk_dir = Path(desk_dir)
    desk_dir.mkdir(parents=True, exist_ok=True)
    date = content["date"]
    shutil.copy(ROOT / "template" / "desk.css", desk_dir / "desk.css")
    shutil.copy(ROOT / "template" / "desk.js", desk_dir / "desk.js")
    page = desk_dir / f"{date}.html"
    page.write_text(build_html(content), encoding="utf-8")
    # archive: replace any earlier entries for this date, then add today's items
    arch = [e for e in desk_io.load_archive() if e["d"] != date]
    for it in content["items"]:
        arch.append({"d": date, "t": it["title"], "s": it["source_label"], "g": it.get("tags", []), "u": it["url"], "k": it["kind"]})
    desk_io.save_archive(arch)
    desk_io.save_days(desk_io.scan_days())
    return page
