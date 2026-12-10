"""How active each project has been lately, so the desk favors papers for the work you are doing now.

Counts session logs from the last N days (and the newest To-Do file) that mention a project's activity_terms.
Free, local, no model tokens. Returns {project: {"sessions": n, "bonus": 0..max_bonus}}.
"""
import re
from datetime import datetime, timedelta

from common import load_json_config, vault_path


def project_activity(run_date):
    cfg = load_json_config("profile")
    acfg = cfg.get("activity", {"days": 10, "max_bonus": 0.15})
    cutoff = (datetime.strptime(run_date, "%Y-%m-%d") - timedelta(days=acfg["days"])).strftime("%Y-%m-%d")
    docs = []
    logs, todo_dir = vault_path("sessionLogsFolder"), vault_path("todoFolder")
    for day in (logs.glob("20*") if logs else []):
        if day.is_dir() and day.name >= cutoff:
            for f in day.glob("*.md"):
                docs.append(f.name + " " + f.read_text(encoding="utf-8", errors="ignore")[:6000])
    todos = sorted(todo_dir.glob("*To-Do.md")) if todo_dir else []
    if todos:
        docs.append(todos[-1].read_text(encoding="utf-8", errors="ignore").split("Nearby")[0])   # the 'Right now' block
    counts = {}
    for name, p in cfg["projects"].items():
        terms = [t.lower() for t in p.get("activity_terms", [])]
        pats = [re.compile(rf"\b{re.escape(t)}\b") for t in terms]
        counts[name] = sum(1 for d in docs if any(pt.search(d.lower()) for pt in pats)) if pats else 0
    top = max(counts.values()) or 1
    return {n: {"sessions": c, "bonus": round(acfg["max_bonus"] * c / top, 3)} for n, c in counts.items()}


if __name__ == "__main__":
    for k, v in sorted(project_activity(datetime.now().strftime("%Y-%m-%d")).items(), key=lambda x: -x[1]["sessions"]):
        print(f"{k:32} {v['sessions']:3}  bonus {v['bonus']}")
