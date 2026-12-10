"""Everything you have already seen, so a paper is never offered twice.

Sources, checked in this order for each new paper:
  1. IDs (doi, arXiv id, PubMed id) from an older brief index, if oldIndexFile is set
  2. IDs and titles of the paper notes in literaturePapersFolder (your Zotero-backed library), if set
  3. papers the new desk has already shown (archive.js)
  4. near-duplicates: a title that embeds almost the same as a seen title (preprint vs journal version, v1 vs v2)

Free, local, no model tokens.
"""
import hashlib
import json
import re

import numpy as np

import desk_io
from common import DATA, norm_title, vault_path

LIT_PAPERS = vault_path("literaturePapersFolder")
OLD_INDEX = vault_path("oldIndexFile")
NEAR_DUP_COS = 0.93
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>)\]]+", re.I)


def _ids_for(doi="", arxiv_id="", pmid=""):
    out = set()
    doi = (doi or "").lower().replace("https://doi.org/", "").strip().rstrip(".")
    if doi:
        out.add("doi:" + doi)
        if doi.startswith("10.48550/arxiv."):
            out.add("arxiv:" + doi.split("arxiv.", 1)[1])
    if arxiv_id:
        out.add("arxiv:" + re.sub(r"v\d+$", "", arxiv_id.lower()))
    if pmid:
        out.add("pmid:" + str(pmid))
    return out


class Seen:
    def __init__(self):
        self.ids = {}            # id -> where it was seen
        self.titles = {}         # normalized title -> (raw title, where)
        self._vecs = None
        self._raw_titles = []
        self._load()

    def _load(self):
        if OLD_INDEX and OLD_INDEX.exists():
            for k, v in json.loads(OLD_INDEX.read_text(encoding="utf-8")).get("items", {}).items():
                if not k.startswith("news:"):
                    self.ids[k.lower()] = f"old brief, first seen {v.get('first_seen', '?')}"
        for f in (LIT_PAPERS.glob("*.md") if LIT_PAPERS else []):
            head = f.read_text(encoding="utf-8", errors="ignore")[:3500]
            m = re.search(r'^title:\s*"?(.*?)"?\s*$', head, re.M)
            title = m.group(1).strip() if m else ""
            where = f"your library ({f.stem})"
            if title:
                self.titles[norm_title(title)] = (title, where)
            for d in DOI_RE.findall(head):
                for i in _ids_for(doi=d):
                    self.ids[i] = where
            for aid in re.findall(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", head, re.I):
                self.ids["arxiv:" + aid] = where
        for e in desk_io.load_archive():
            if e.get("k") == "papers":
                self.titles[norm_title(e["t"])] = (e["t"], f"already shown on the desk, {e['d']}")
                for d in DOI_RE.findall(e.get("u", "")):
                    for i in _ids_for(doi=d):
                        self.ids[i] = f"already shown on the desk, {e['d']}"
        self._raw_titles = [(t, w) for t, w in self.titles.values()]

    def _title_matrix(self):
        if self._vecs is None:
            import score
            key = hashlib.sha1("\n".join(t for t, _ in self._raw_titles).encode(), usedforsecurity=False).hexdigest()[:12]
            cache = DATA / ".cache" / f"seen_titles_{key}.npy"
            if cache.exists():
                self._vecs = np.load(cache)
            else:
                self._vecs = score.embed([t for t, _ in self._raw_titles]) if self._raw_titles else np.zeros((0, 384), dtype=np.float32)
                cache.parent.mkdir(parents=True, exist_ok=True)
                np.save(cache, self._vecs)
        return self._vecs

    def filter(self, papers):
        """Returns (fresh papers, dropped list of {title, reason}). Exact checks first, embeddings only for the rest."""
        import score
        fresh, dropped = [], []
        pending = []
        for p in papers:
            ids = _ids_for(p.get("doi", ""), p.get("arxiv_id", ""), p.get("pmid", ""))
            hit = next((self.ids[i] for i in ids if i in self.ids), None)
            if hit:
                dropped.append({"title": p["title"], "reason": hit}); continue
            t = self.titles.get(norm_title(p["title"]))
            if t:
                dropped.append({"title": p["title"], "reason": t[1]}); continue
            pending.append(p)
        mat = self._title_matrix()
        if pending and len(mat):
            vecs = score.embed([p["title"] for p in pending])
            sims = vecs @ mat.T
            for p, row in zip(pending, sims):
                j = int(row.argmax())
                if row[j] >= NEAR_DUP_COS:
                    dropped.append({"title": p["title"], "reason": f"near-duplicate of {self._raw_titles[j][0][:60]} ({self._raw_titles[j][1]})"})
                else:
                    fresh.append(p)
        else:
            fresh += pending
        return fresh, dropped
