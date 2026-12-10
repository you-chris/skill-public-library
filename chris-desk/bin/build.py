"""Stage 2b + 3: validate content.json, fetch images, render the page, update archive.js and days.js.

    python build.py --date YYYY-MM-DD [--no-images] [--force]
"""
import argparse
import json
import subprocess  # noqa: S404 - runs the research-sources script
import sys
from datetime import datetime

import desk_io
import images
import render
import validate
from common import DATA
from fetch_all import RESEARCH_SOURCES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--force", action="store_true", help="render even if validation finds errors")
    args = ap.parse_args()
    src = DATA / "work" / args.date / "content.json"
    content = json.loads(src.read_text(encoding="utf-8"))
    cand_file = DATA / "out" / args.date / "candidates.json"
    if cand_file.exists() and not content.get("meta", {}).get("scanned"):
        counts = json.loads(cand_file.read_text(encoding="utf-8"))["stats"]["raw_counts"]
        content.setdefault("meta", {})["scanned"] = sum(counts.values())
    errs, warns = validate.check(content)
    for w in warns:
        print("warning:", w)
    for e in errs:
        print("ERROR:", e)
    if errs and not args.force:
        print(f"\n{len(errs)} errors. Fix content.json and run again.")
        sys.exit(1)
    if not args.no_images:
        for n in images.fetch_for(content, desk_io.DESK_DIR):
            print("image", n)
    content["generated"] = datetime.now().strftime("%H:%M")
    page = render.render_page(content)
    (DATA / "work" / args.date / "rendered_content.json").write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nWrote {page}  ({page.stat().st_size // 1024} KB), {len(content['items'])} items, {len(warns)} warnings")
    keep_papers(content)


def keep_papers(content):
    """Save the day's picked papers into Zotero ('Research-Source Skill', tagged found-by:chris-desk) via research-sources.
    Best effort: queued if Zotero is closed, and never fails the build."""
    dois = []
    for it in content.get("items", []):
        url = it.get("url") or ""
        if it.get("kind") != "papers":
            continue
        if "doi.org/" in url:
            dois.append(url.split("doi.org/", 1)[1])
        elif "arxiv.org/abs/" in url:
            dois.append(url.rsplit("/abs/", 1)[1])
    if not dois:
        return
    try:
        proc = subprocess.run([sys.executable, RESEARCH_SOURCES, "keep", *dois, "--by", "chris-desk", "--why", "cited"],  # noqa: S603
                              capture_output=True, text=True, encoding="utf-8", timeout=300, check=False)
        res = json.loads(proc.stdout)["results"]
        print("zotero:", ", ".join(f"{r['doi']} {r['status']}" for r in res))
    except Exception as exc:  # noqa: BLE001 - keeping papers must never break the desk
        print("zotero: keep step skipped:", f"{type(exc).__name__}: {exc}"[:160])


if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
