"""Writes Candidates.html, the page you review after a dry run."""
import html

E = html.escape
CSS = """
:root{--bg:#f6f7f5;--card:#fff;--ink:#1e2b33;--muted:#5b6770;--rule:#d5dbdd;--sage:#3f7a49;--blue:#2f6f8f;--bad:#a23b2a;--soft:#e3eef3}
@media(prefers-color-scheme:dark){:root{--bg:#131a1e;--card:#1b242a;--ink:#e3e8ea;--muted:#9aa7ae;--rule:#2c373d;--sage:#8fcb99;--blue:#86bcd8;--bad:#e8907f;--soft:#1f3440}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif;padding:28px}
.wrap{max-width:1180px;margin:0 auto}h1{font:600 1.9rem/1.1 Georgia,serif;margin:0 0 4px}h2{font:600 1.25rem Georgia,serif;margin:34px 0 10px}
.sub{color:var(--muted);margin:0 0 18px}.pill{display:inline-block;border:1px solid var(--rule);border-radius:20px;padding:2px 12px;margin:0 6px 6px 0;background:var(--card)}
.ok{color:var(--sage);font-weight:600}.bad{color:var(--bad);font-weight:600}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--rule);border-radius:8px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--rule);vertical-align:top}th{font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);background:var(--soft)}
td.n{white-space:nowrap;font-variant-numeric:tabular-nums}.bar{height:7px;background:var(--rule);border-radius:4px;width:90px;margin-top:4px}.bar i{display:block;height:7px;border-radius:4px;background:var(--sage)}
.sn{color:var(--muted);font-size:13px}a{color:var(--blue)}.tag{display:inline-block;background:var(--soft);border-radius:4px;padding:0 6px;margin:2px 4px 0 0;font-size:12px}
.note{background:var(--soft);border-radius:8px;padding:10px 14px;margin:10px 0}
"""


def _score(it):
    return f'<td class="n">{it["score"]:.2f}<div class="bar"><i style="width:{int(it["score"] * 100)}%"></i></div><div class="sn">emb {it["embed"]:.2f} · kw {it["kw"]}</div></td>'


def _row(it, kind):
    link = it.get("link") or it.get("url") or "#"
    src = it.get("source") or it.get("venue") or ""
    snippet = (it.get("abstract") if kind == "papers" else it.get("summary")) or ""
    tags = "".join(f'<span class="tag">{E(k)}</span>' for k in it.get("kw_hits", [])[:6])
    extra = ""
    if kind == "papers":
        ft = it.get("fulltext")
        extra = f' · {"open access" if it.get("oa") else "closed/unknown"}' + (f' · full text: <b class="{"ok" if ft["ok"] else "bad"}">{"read" if ft["ok"] else "failed"}</b>' if ft else "")
    return (f'<tr>{_score(it)}<td><a href="{E(link)}">{E(it["title"])}</a><div class="sn">{E(src)} · {E(it.get("date") or "")}'
            f'{" · paywalled" if it.get("paywalled") else ""}{extra}</div><div class="sn">{E(snippet[:260])}</div>{tags}</td>'
            f'<td>{E(it.get("affects") or "")}</td></tr>')


def write_report(path, stats, health, ft_rows, picks):
    bad = [h for h in health if not h["ok"]]
    pills = ([("run time", f"{stats['secs_total']}s")]
             + [(f"{k} fetched", v) for k, v in stats["raw_counts"].items()]
             + [(f"{k} after dedup", v) for k, v in stats["after_dedup"].items()])
    parts = [f"<!doctype html><meta charset=utf-8><title>Candidates {E(stats['date'])}</title><style>{CSS}</style><div class=wrap>",
             f"<h1>Dry run: candidates for {E(stats['date'])}</h1>",
             "<p class=sub>Stage 1 of the new desk pipeline. Fetch, dedupe, score, pick, and read full text. <b>No model tokens were used.</b></p>",
             "<div class=note>This is what Claude would see in stage 3: about "
             f"<b>{stats['stage3_candidate_payload_tokens_est']:,} tokens</b> of candidates, plus instructions and style notes. "
             f"Full text for 3 finalists (Methods, Results, tables only): about <b>{stats['fulltext_tokens_est_for_3_finalists']:,} tokens</b> "
             f"({stats['fulltext_ok']} of 3 read).</div>",
             "<p>" + "".join(f'<span class="pill">{E(k)}: {v}</span>' for k, v in pills) + "</p>"]
    for kind, title in (("papers", "Papers"), ("tech", "Tech news"), ("academy", "Academy news")):
        parts.append(f"<h2>{title} <span class=sn>top {len(picks[kind])}</span></h2><table><tr><th>Score</th><th>Candidate</th><th>Affects</th></tr>")
        parts += [_row(i, kind) for i in picks[kind]]
        parts.append("</table>")
    parts.append("<h2>Full-text trial <span class=sn>top papers, open-access routes only</span></h2><table><tr><th>Paper</th><th>Route</th><th>Result</th><th>Methods / Results / Tables (chars)</th><th>≈ tokens</th></tr>")
    for r in ft_rows:
        c = r["chars"]
        parts.append(f'<tr><td>{E(r["title"][:90])}<div class="sn">{E(r["venue"])}</div></td><td>{E(r["route"])}</td>'
                     f'<td class="{"ok" if r["ok"] else "bad"}">{"read" if r["ok"] else E(r["error"][:90])}</td>'
                     f'<td class="n">{c["methods"]:,} / {c["results"]:,} / {c["tables"]:,}</td><td class="n">{r["est_tokens"]:,}</td></tr>')
    parts.append("</table>")
    parts.append(f"<h2>Source health <span class=sn>{len(health) - len(bad)} ok, {len(bad)} failed</span></h2><table><tr><th>Kind</th><th>Source</th><th>Status</th><th>Items</th><th>Secs</th></tr>")
    for h in sorted(health, key=lambda x: (x["ok"], x["kind"], x["source"])):
        parts.append(f'<tr><td>{E(h["kind"])}</td><td>{E(h["source"])}<div class="sn">{E(h.get("url", h.get("project", "")))[:80]}</div></td>'
                     f'<td class="{"ok" if h["ok"] else "bad"}">{"ok" if h["ok"] else E(h["error"])}</td><td class="n">{h.get("kept", "")}{(" of " + str(h["raw"])) if h.get("raw") is not None else ""}</td><td class="n">{h["secs"]}</td></tr>')
    parts.append("</table></div>")
    path.write_text("".join(parts), encoding="utf-8")
