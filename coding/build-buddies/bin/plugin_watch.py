"""List notable upstream changes since the copies in vendor/.

Reads vendor/vendor.json (the version and date each copy was taken from), asks GitHub for the
upstream version and for commits to that project since then, drops chores and docs, and prints
what is left. It only reads: nothing is installed or changed.

  python plugin_watch.py            report for every project
  python plugin_watch.py --quiet    print only projects that have something notable

Set GITHUB_TOKEN to raise the API rate limit (the default is plenty for three projects).
"""
import argparse
import base64
import datetime
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "vendor" / "vendor.json"
API = "https://api.github.com"
QUIET_PREFIX = re.compile(r"^(chore|docs|test|tests|ci|style|build|refactor)(\(.*?\))?!?:", re.IGNORECASE)


def get_json(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "plugin-watch"})  # noqa: S310 - https GitHub API only
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - https GitHub API only
        return json.load(resp)


def is_notable(message: str) -> bool:
    """A commit is worth reading unless it is a chore, docs, test, CI or refactor change."""
    first = message.splitlines()[0] if message else ""
    return bool(first) and not QUIET_PREFIX.match(first) and not first.lower().startswith("merge ")


def after(since: str) -> str:
    """One second after `since`, so the commit the copy was taken from is not listed again."""
    when = datetime.datetime.fromisoformat(since.replace("Z", "+00:00")) + datetime.timedelta(seconds=1)
    return when.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def upstream_version(project: dict) -> str:
    url = f"{API}/repos/{project['repo']}/contents/{urllib.parse.quote(project['version_file'])}"
    return json.loads(base64.b64decode(get_json(url)["content"]))["version"]


def notable_commits(project: dict) -> list[tuple[str, str]]:
    query = urllib.parse.urlencode({"path": project["path"], "since": after(project["since"]), "per_page": 100})
    commits = get_json(f"{API}/repos/{project['repo']}/commits?{query}")
    out = []
    for c in commits:
        message = c["commit"]["message"]
        if is_notable(message):
            out.append((c["commit"]["committer"]["date"][:10], message.splitlines()[0]))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--quiet", action="store_true", help="print only projects with something notable")
    args = parser.parse_args()
    projects = json.loads(CONFIG.read_text(encoding="utf-8"))["projects"]
    failed = False
    for p in projects:
        try:
            latest = upstream_version(p)
            commits = notable_commits(p)
        except Exception as exc:  # noqa: BLE001 - report and carry on with the other projects
            print(f"{p['name']}: could not check ({exc})")
            failed = True
            continue
        if not commits and latest == p["version"]:
            if not args.quiet:
                print(f"{p['name']}: up to date ({p['version']})")
            continue
        print(f"{p['name']}: copied {p['version']}, upstream {latest}, {len(commits)} notable change(s)")
        for date, line in commits[:15]:
            print(f"  {date}  {line}")
        if len(commits) > 15:
            print(f"  ... and {len(commits) - 15} more")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
