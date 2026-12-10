"""Stage 1b: score every candidate against your projects. Free, local, no model tokens.

score = 0.7 * embedding relevance + 0.3 * keyword relevance (+ a small venue bonus for papers)
  embedding: local all-MiniLM-L6-v2 (downloaded once into modelCacheDir), cosine to each project text
  keyword:   whole-word hits per project (title hits count double), capped
"""
import hashlib
import re

import numpy as np

from common import DATA, config_path, load_json_config, vault_path

CONTEXTS = vault_path("contextsFolder")
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_CACHE = config_path("modelCacheDir")
W_EMB, W_KW = 0.7, 0.3
EMB_FLOOR, EMB_SPAN = 0.15, 0.45     # cosine 0.15 scores 0, cosine 0.60 scores 1
KW_CAP = 6
_model = None


def _get_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL_NAME, cache_dir=str(MODEL_CACHE))
    return _model


def embed(texts):
    v = np.array(list(_get_model().embed(list(texts))), dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def _section(md, name):
    m = re.search(rf"^## {re.escape(name)}[^\n]*\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    return m.group(1).strip() if m else ""


def _strip(t):
    t = re.sub(r"\(source::[^)]*\)", "", t)
    t = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", t)
    return " ".join(t.split())


def load_profile():
    cfg = load_json_config("profile")
    docs = []
    for name, p in cfg["projects"].items():
        text = p.get("text") or ""
        if p.get("context") and CONTEXTS:
            f = CONTEXTS / p["context"]
            if f.exists():
                md = f.read_text(encoding="utf-8")
                text = _strip(_section(md, "What this is") + " " + _section(md, "Current state (one line)") + " " + _section(md, "Where it stands"))[:1100] or text
        docs.append({"label": name, "kind": "project", "text": text or name})
    for t in cfg["interests"]:
        docs.append({"label": "General interest", "kind": "interest", "text": t})
    key = hashlib.sha1("\n".join(d["text"] for d in docs).encode(), usedforsecurity=False).hexdigest()[:12]
    cache = DATA / ".cache" / f"profile_{key}.npy"
    if cache.exists():
        mat = np.load(cache)
    else:
        mat = embed([d["text"] for d in docs])
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, mat)
    kw = {n: [k.lower() for k in p["keywords"]] for n, p in cfg["projects"].items()}
    return {"docs": docs, "mat": mat, "kw": kw, "venues": [v.lower() for v in cfg.get("preferred_venues", [])]}


def _kw_score(title, body, words):
    hits, pts = [], 0
    for w in words:
        pat = rf"\b{re.escape(w)}s?\b"
        if re.search(pat, title):
            pts += 2; hits.append(w)
        elif re.search(pat, body):
            pts += 1; hits.append(w)
    return pts, hits


def score_items(items, profile, text_field):
    """Adds embed, kw, project, kw_hits, score. Keeps the vector in item['_v'] for de-duplication."""
    if not items:
        return items
    texts = [f"{it['title']}. {(it.get(text_field) or '')[:600]}" for it in items]
    E = embed(texts)
    sims = E @ profile["mat"].T
    proj_idx = [i for i, d in enumerate(profile["docs"]) if d["kind"] == "project"]
    for it, vec, row in zip(items, E, sims):
        title, body = it["title"].lower(), (it.get(text_field) or "").lower()
        emb_all = float(row.max())
        best_proj_i = max(proj_idx, key=lambda i: row[i])
        emb_proj, proj_emb = float(row[best_proj_i]), profile["docs"][best_proj_i]["label"]
        best_kw, kw_proj, kw_hits = 0, "", []
        for name, words in profile["kw"].items():
            pts, hits = _kw_score(title, body, words)
            if pts > best_kw:
                best_kw, kw_proj, kw_hits = pts, name, hits
        affects = kw_proj if best_kw >= 2 else (proj_emb if emb_proj >= 0.30 else "")
        e_part = min(max((emb_all - EMB_FLOOR) / EMB_SPAN, 0), 1)
        k_part = min(best_kw / KW_CAP, 1)
        bonus = 0.04 if any(v in (it.get("venue") or "").lower() for v in profile["venues"]) else 0.0
        it.update({"best_doc": profile["docs"][int(row.argmax())]["text"][:40], "embed": round(emb_all, 3), "kw": best_kw, "kw_hits": kw_hits, "affects": affects,
                   "score": round(W_EMB * e_part + W_KW * k_part + bonus, 3), "venue_bonus": bonus, "_v": vec})
    return items


def pick(items, n, dup_cos=0.9):
    """Top n by score, skipping near-duplicates of something already chosen."""
    chosen = []
    for it in sorted(items, key=lambda x: x["score"], reverse=True):
        if len(chosen) >= n:
            break
        if any(float(np.dot(it["_v"], c["_v"])) > dup_cos for c in chosen):
            continue
        chosen.append(it)
    return chosen


def pick_diverse(items, n, max_per=2, dup_cos=0.9):
    """Like pick(), but at most max_per items per project (by item['affects']), so one hot topic cannot fill the list."""
    chosen, per = [], {}
    for it in sorted(items, key=lambda x: x["score"], reverse=True):
        if len(chosen) >= n:
            break
        key = it.get("affects") or "other"
        if per.get(key, 0) >= max_per or any(float(np.dot(it["_v"], c["_v"])) > dup_cos for c in chosen):
            continue
        chosen.append(it)
        per[key] = per.get(key, 0) + 1
    return chosen
