"""Render a linkedin-post draft inside a mock LinkedIn feed page, with a Web / Mobile toggle.

Usage: python preview.py "<draft.md>"   -> prints the path of the HTML preview it wrote.
Reads the first ``` block in the draft. Photos come from the draft's `photos:` (or `photo:`)
frontmatter as [[vault-relative links]]; several photos show as a slideshow with arrows.
Images are embedded, so the HTML opens on its own. Output goes to %TEMP%/linkedin-preview/.
Open with #mobile at the end of the URL to start in the phone view.
"""
import base64
import html
import json
import re
import sys
import tempfile
from pathlib import Path

LIMIT = 3000  # LinkedIn post character limit
SKILL = Path(__file__).resolve().parent.parent


def load_config() -> dict:
    """personal-config.json (private, never synced) if present, else config.example.json."""
    for name in ("personal-config.json", "config.example.json"):
        f = SKILL / name
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    sys.exit("No config found: copy config.example.json to personal-config.json and fill it in (see SETUP.md).")


CONFIG = load_config()
NAME = CONFIG.get("name", "Your Name")
HEADLINE = CONFIG.get("headline", "Your headline")
HEADSHOT = Path(CONFIG["headshot"]).expanduser() if CONFIG.get("headshot") else Path("")
VAULT = Path(CONFIG.get("vaultPath", "~/Documents/Notes")).expanduser()


def post_text(md: str) -> str:
    m = re.search(r"```[^\n]*\n(.*?)```", md, re.S)
    if not m:
        sys.exit("No ``` block with the post found in the draft.")
    return m.group(1).strip("\n")


def body_html(text: str) -> str:
    out = html.escape(text)
    out = re.sub(r"(https?://\S+)", r'<a>\1</a>', out)
    out = re.sub(r"(?<![\w&])#(\w+)", r'<a>#\1</a>', out)
    return out




def data_uri(p: Path) -> str:
    mime = {".png": "image/png", ".webp": "image/webp"}.get(p.suffix.lower(), "image/jpeg")
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def photo_paths(md: str) -> list[Path]:
    fm = md.split("---", 2)[1] if md.startswith("---") else ""
    links = re.findall(r"\[\[([^\]|]+\.(?:png|jpe?g|webp))\]\]", fm, re.I)
    return [VAULT / link for link in links if (VAULT / link).exists()]


def photos(md: str) -> list[str]:
    return [data_uri(p) for p in photo_paths(md)]


# --- small inline icons (stroke, currentColor) ---
def icon(name, size=24):
    paths = {
        "home": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
        "net": '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6M14 20c.3-2.6 1.6-4.5 4-4.5s3 1.5 3 4.5"/>',
        "jobs": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
        "msg": '<path d="M4 5h16v11H9l-5 4z"/>',
        "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0"/>',
        "grid": '<path d="M5 5h2v2H5zM11 5h2v2h-2zM17 5h2v2h-2zM5 11h2v2H5zM11 11h2v2h-2zM17 11h2v2h-2zM5 17h2v2H5zM11 17h2v2h-2zM17 17h2v2h-2z"/>',
        "search": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
        "like": '<path d="M7 11v9H4v-9zM7 11l4-7c1.5 0 2.5 1 2 3l-1 3h6a2 2 0 0 1 2 2l-2 6a2 2 0 0 1-2 2H7"/>',
        "comment": '<path d="M4 5h16v11h-7l-5 4v-4H4z"/><path d="M8 9h8M8 12h5"/>',
        "repost": '<path d="M17 3l3 3-3 3M20 6H8a4 4 0 0 0-4 4v1M7 21l-3-3 3-3M4 18h12a4 4 0 0 0 4-4v-1"/>',
        "send": '<path d="M21 3L10 14M21 3l-7 18-4-7-7-4z"/>',
        "photo": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 8"/>',
        "video": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9l5 3-5 3z"/>',
        "article": '<rect x="4" y="4" width="16" height="16" rx="1"/><path d="M8 8h8M8 12h8M8 16h5"/>',
        "plus": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8M8 12h8"/>',
        "dots": '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
        "x": '<path d="M6 6l12 12M18 6L6 18"/>',
        "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{paths[name]}</svg>')


def bars(widths, h=10, gap=8):
    return "".join(f'<div class="bar" style="width:{w}%;height:{h}px;margin-bottom:{gap}px"></div>' for w in widths)


def ghost_post(seed: int, img: bool = True) -> str:
    hues = [(212, 190), (28, 350), (160, 200), (265, 220)]
    a, b = hues[seed % len(hues)]
    pic = (f'<div class="gimg" style="background:linear-gradient(135deg,hsl({a} 45% 70%),hsl({b} 40% 55%))"></div>'
           if img else "")
    return f"""
<article class="card post ghost">
  <div class="phead"><div class="gav"></div><div style="flex:1;padding-top:4px">{bars([38, 62, 22], 9, 6)}</div></div>
  <div class="gbody">{bars([96, 92, 70], 10, 8)}</div>
  {pic}
  <div class="actions">{''.join(f'<span>{icon(i, 20)}<i class="bar" style="width:46px;height:9px"></i></span>' for i in ("like", "comment", "repost", "send"))}</div>
</article>"""


def real_post(text: str, imgs: list[str], av: str) -> str:
    if imgs:
        n = len(imgs)
        arrows = ("" if n == 1 else
                  '<button class="nav l" onclick="go(this,-1)">&#8249;</button>'
                  '<button class="nav r" onclick="go(this,1)">&#8250;</button>'
                  f'<div class="ct">1 / {n}</div>')
        media = f'<div class="ss" data-i="0"><img src="{imgs[0]}" alt="">{arrows}</div>'
    else:
        media = ""
    return f"""
<article class="card post real">
  <div class="phead">
    <img class="pav" src="{av}" alt="">
    <div style="flex:1;min-width:0">
      <div><b class="nm">{NAME}</b> <span class="muted">• You</span></div>
      <div class="muted small ell">{HEADLINE}</div>
      <div class="muted small">Now • {icon('globe', 13)}</div>
    </div>
    <div class="muted ctl">{icon('dots', 22)}{icon('x', 22)}</div>
  </div>
  <div class="txtwrap"><div class="body clamp">{body_html(text)}</div>
    <button class="more" onclick="var b=this.previousElementSibling;b.classList.toggle('clamp');this.textContent=b.classList.contains('clamp')?'…more':'…less'">…more</button></div>
  {media}
  <div class="actions real-actions">
    <span>{icon('like', 20)}Like</span><span>{icon('comment', 20)}Comment</span>
    <span>{icon('repost', 20)}Repost</span><span>{icon('send', 20)}Send</span>
  </div>
</article>"""


def web_view(post: str, av: str) -> str:
    navs = [("home", "Home", True), ("net", "My Network", False), ("jobs", "Jobs", False),
            ("msg", "Messaging", False), ("bell", "Notifications", False)]
    nav = "".join(f'<div class="ni{" on" if on else ""}">{icon(i)}<span>{lbl}</span></div>' for i, lbl, on in navs)
    return f"""
<div class="view" data-v="web">
  <div class="topnav"><div class="tn-in">
    <div class="logo">in</div>
    <div class="search">{icon('search', 18)}<span>I'm looking for…</span></div>
    <div class="navs">{nav}<div class="ni"><img class="mini" src="{av}" alt=""><span>Me ▾</span></div>
      <div class="ni sep">{icon('grid')}<span>For Business ▾</span></div></div>
  </div></div>
  <main class="cols">
    <aside class="left">
      <div class="card prof"><div class="banner"></div><img class="bigav" src="{av}" alt="">
        <div class="pinfo"><b>{NAME}</b><div class="small">{HEADLINE}</div>
        <div class="small muted">Washington DC-Baltimore Area</div></div></div>
      <div class="card pad">{bars([70, 30], 9, 14)}{bars([60, 25], 9, 4)}</div>
      <div class="card pad">{bars([45, 55, 40, 50], 9, 16)}</div>
    </aside>
    <section class="mid">
      <div class="card start">
        <div class="srow"><img class="pav" src="{av}" alt=""><div class="spill">Start a post</div></div>
        <div class="sacts"><span style="color:#5f9b41">{icon('video')} Video</span><span style="color:#378fe9">{icon('photo')} Photo</span><span style="color:#e06847">{icon('article')} Write article</span></div>
      </div>
      <div class="sort"><span></span><small>Sort by: <b>Top</b> ▾</small></div>
      {post}
      {ghost_post(0)}{ghost_post(1, False)}{ghost_post(2)}
    </section>
    <aside class="right">
      <div class="card pad"><b style="font-size:16px">LinkedIn News</b><div style="height:14px"></div>
        {''.join(f'<div class="news">{bars([88, 55], 9, 6)}<div class="bar" style="width:35%;height:7px"></div></div>' for _ in range(5))}
      </div>
      <div class="foot">{bars([80, 70, 60], 7, 10)}</div>
    </aside>
  </main>
</div>"""


def mobile_view(post: str, av: str) -> str:
    tabs = [("home", "Home", True), ("net", "Network", False), ("plus", "Post", False),
            ("bell", "Notifications", False), ("jobs", "Jobs", False)]
    tab = "".join(f'<div class="ti{" on" if on else ""}">{icon(i, 22)}<span>{lbl}</span></div>' for i, lbl, on in tabs)
    return f"""
<div class="view" data-v="mobile" style="display:none">
  <div class="phone">
    <div class="status"><b>9:41</b><svg width="58" height="12" viewBox="0 0 58 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5" width="3" height="7" rx="1"/><rect x="10" y="2" width="3" height="10" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/><rect x="30" y="1" width="22" height="10" rx="3" fill="none" stroke="#000"/><rect x="32" y="3" width="15" height="6" rx="1.5"/><rect x="53" y="4" width="2" height="4" rx="1"/></svg></div>
    <div class="mtop"><img class="mini" src="{av}" alt=""><div class="search m">{icon('search', 16)}<span>Search</span></div>{icon('msg', 22)}</div>
    <div class="mscroll">
      {post}
      {ghost_post(3)}{ghost_post(0, False)}{ghost_post(1)}
    </div>
    <div class="tabbar">{tab}</div>
  </div>
</div>"""


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f4f2ee;font:14px/20px -apple-system,system-ui,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:rgba(0,0,0,.9)}
.muted{color:rgba(0,0,0,.6)} .small{font-size:12px;line-height:16px}
.ell{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card{background:#fff;border-radius:8px;box-shadow:0 0 0 1px rgba(0,0,0,.08);margin-bottom:8px}
.pad{padding:16px}
.bar{background:#dcdad6;border-radius:6px;filter:blur(1.2px)}
.ghost{opacity:.85}
/* toolbar */
.tool{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:50;display:flex;gap:10px;align-items:center;background:#1d2226;color:#fff;
  padding:6px 8px 6px 14px;border-radius:20px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.tg{border:0;background:transparent;color:#cfd3d6;font:600 13px inherit;font-family:inherit;padding:5px 12px;border-radius:14px;cursor:pointer}
.tg.on{background:#fff;color:#1d2226}
/* top nav */
.topnav{background:#fff;border-bottom:1px solid rgba(0,0,0,.08);position:sticky;top:0;z-index:10}
.tn-in{max-width:1128px;margin:0 auto;height:52px;display:flex;align-items:center;gap:8px;padding:0 12px}
.logo{width:34px;height:34px;background:#0a66c2;color:#fff;border-radius:4px;font:700 22px/34px Arial,sans-serif;text-align:center;letter-spacing:-1px}
.search{display:flex;align-items:center;gap:8px;background:#edf3f8;border-radius:4px;height:34px;padding:0 10px;width:280px;color:rgba(0,0,0,.6)}
.navs{margin-left:auto;display:flex;height:52px}
.ni{display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:80px;color:rgba(0,0,0,.6);font-size:12px;line-height:16px;border-bottom:2px solid transparent}
.ni.on{color:rgba(0,0,0,.9);border-bottom-color:rgba(0,0,0,.9)}
.ni.sep{border-left:1px solid rgba(0,0,0,.08);padding-left:8px}
.mini{width:24px;height:24px;border-radius:50%;object-fit:cover}
/* columns */
.cols{max-width:1128px;margin:24px auto;display:flex;gap:24px;align-items:flex-start;padding:0 12px}
.left{width:225px;flex:none} .right{width:300px;flex:none} .mid{width:555px;flex:none}
.prof{overflow:hidden;text-align:left}
.banner{height:58px;background:linear-gradient(120deg,#cfd8dc,#a9b9c0)}
.bigav{width:72px;height:72px;border-radius:50%;border:2px solid #fff;object-fit:cover;margin:-36px 0 0 16px;display:block}
.pinfo{padding:8px 16px 16px}.pinfo b{font-size:18px;line-height:24px;display:block;margin-bottom:4px}
.start{padding:12px 16px 4px}
.srow{display:flex;gap:8px;align-items:center}
.spill{flex:1;border:1px solid rgba(0,0,0,.4);border-radius:35px;height:48px;line-height:46px;padding-left:16px;font-weight:600;color:rgba(0,0,0,.6)}
.sacts{display:flex;justify-content:space-around;padding:8px 0;font-weight:600;color:rgba(0,0,0,.6)}
.sacts span{display:flex;align-items:center;gap:8px}
.sort{display:flex;align-items:center;gap:8px;margin:0 0 8px}.sort span{flex:1;border-top:1px solid #c8c7c4}.sort small{color:rgba(0,0,0,.6)}
.news{margin-bottom:16px}
.foot{padding:8px 24px}
/* posts */
.post{padding-top:12px;overflow:hidden}
.phead{display:flex;gap:8px;padding:0 16px;margin-bottom:8px}
.pav{width:48px;height:48px;border-radius:50%;object-fit:cover;flex:none}
.gav{width:48px;height:48px;border-radius:50%;background:#dcdad6;filter:blur(1.2px);flex:none}
.nm{font-weight:600}
.ctl{display:flex;gap:6px;align-self:flex-start}
.txtwrap{position:relative;padding:0 16px 8px}
.body{white-space:pre-wrap;overflow-wrap:anywhere}
.body a{color:#0a66c2;font-weight:600}
.clamp{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.more{position:absolute;right:16px;bottom:8px;border:0;font:inherit;color:rgba(0,0,0,.6);cursor:pointer;padding:0 0 0 28px;
  background:linear-gradient(90deg,rgba(255,255,255,0),#fff 26px)}
.more:hover{color:#0a66c2;text-decoration:underline}
.gbody{padding:4px 16px 8px}
.gimg{height:260px;filter:blur(3px);margin:0 -4px}
.ss{position:relative;background:#000}
.ss img{display:block;width:100%;aspect-ratio:16/9;object-fit:contain}
.nav{position:absolute;top:50%;transform:translateY(-50%);width:34px;height:34px;border:0;border-radius:50%;
  background:rgba(255,255,255,.92);font-size:24px;line-height:30px;cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.3)}
.nav.l{left:10px}.nav.r{right:10px}
.ct{position:absolute;top:10px;right:10px;background:rgba(0,0,0,.65);color:#fff;font-size:12px;padding:1px 8px;border-radius:10px}
.actions{display:flex;justify-content:space-around;border-top:1px solid #e8e8e8;margin:0 16px;padding:4px 0}
.actions span{display:flex;align-items:center;gap:6px;padding:10px 8px;color:rgba(0,0,0,.6);font-weight:600}
.real-actions span:hover{background:#f3f3f3;border-radius:4px;cursor:pointer}
/* phone */
.view[data-v=mobile]{padding:24px 0 90px}
.phone{width:390px;height:844px;margin:0 auto;border-radius:44px;background:#f4f2ee;border:10px solid #1d2226;
  overflow:hidden;display:flex;flex-direction:column;box-shadow:0 18px 50px rgba(0,0,0,.25)}
.status{display:flex;justify-content:space-between;padding:10px 26px 4px;background:#fff;font-size:13px}
.mtop{display:flex;align-items:center;gap:10px;background:#fff;padding:6px 12px 8px;color:rgba(0,0,0,.6)}
.mtop .mini{width:30px;height:30px}
.search.m{flex:1;width:auto;height:32px}
.mscroll{flex:1;overflow-y:auto;padding-top:8px}
.mscroll .card{border-radius:0;margin-bottom:6px}
.mscroll .actions span{flex-direction:column;gap:2px;font-size:11px;padding:6px 4px}
.mscroll .gimg{height:200px}
.tabbar{display:flex;justify-content:space-around;background:#fff;border-top:1px solid rgba(0,0,0,.1);padding:6px 0 18px}
.ti{display:flex;flex-direction:column;align-items:center;font-size:10px;color:rgba(0,0,0,.6)}
.ti.on{color:rgba(0,0,0,.9)}
"""

JS = """
const IMGS = %s;
function go(b,d){const ss=b.closest('.ss');let i=(+ss.dataset.i+d+IMGS.length)%%IMGS.length;ss.dataset.i=i;
  ss.querySelector('img').src=IMGS[i];ss.querySelector('.ct').textContent=(i+1)+' / '+IMGS.length}
function tv(v,b){document.querySelectorAll('.view').forEach(e=>e.style.display=e.dataset.v==v?'':'none');
  document.querySelectorAll('.tg').forEach(e=>e.classList.toggle('on',e==b))}
if(location.hash=='#mobile')tv('mobile',document.querySelectorAll('.tg')[1]);
"""


def main():
    draft = Path(sys.argv[1])
    md = draft.read_text(encoding="utf-8")
    text = post_text(md)
    imgs = photos(md)
    av = data_uri(HEADSHOT) if HEADSHOT.is_file() else ""
    post = real_post(text, imgs, av)
    n = len(text)
    count = f'{n:,} / {LIMIT:,} chars' + (' <b style="color:#ff8a65">over limit</b>' if n > LIMIT else "")
    page = f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>LinkedIn preview</title>
<style>{CSS}</style></head><body>
<div class="tool"><span>{count}</span>
  <button class="tg on" onclick="tv('web',this)">Web</button><button class="tg" onclick="tv('mobile',this)">Mobile</button></div>
{web_view(post, av)}
{mobile_view(post, av)}
<script>{JS % json.dumps(imgs)}</script>
</body></html>"""
    out = Path(tempfile.gettempdir()) / "linkedin-preview" / (draft.stem + ".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
