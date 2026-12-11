import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import plugin_watch as pw  # noqa: E402


def test_features_and_fixes_are_notable():
    assert pw.is_notable("feat(pstack): add /reframe (#1324)")
    assert pw.is_notable("fix(pstack): run /statechart on Windows")
    assert pw.is_notable("Give ten plugins explicit versions")


def test_chores_docs_tests_and_merges_are_not():
    for msg in ("chore(pstack): route the seat (#1283)", "docs(pstack): tighten prose", "test: add case",
                "ci: bump action", "refactor(x): rename", "Merge pull request #5 from a/b", ""):
        assert not pw.is_notable(msg), msg


def test_only_the_first_line_decides():
    assert pw.is_notable("feat: new skill\n\nchore: unrelated detail")


def test_since_moves_forward_one_second():
    assert pw.after("2026-10-27T23:12:40Z") == "2026-10-27T23:12:41Z"
    assert pw.after("2026-10-27T16:12:40-07:00") == "2026-10-27T23:12:41Z"


def test_vendor_config_lists_the_three_projects_with_versions():
    import json
    cfg = json.loads((Path(__file__).resolve().parent.parent / "vendor" / "vendor.json").read_text(encoding="utf-8"))
    names = {p["name"]: p for p in cfg["projects"]}
    assert set(names) == {"pstack", "superpowers", "pr-review-toolkit"}
    for p in names.values():
        assert p["version"] and p["since"].endswith("Z") and p["repo"] and p["path"]
