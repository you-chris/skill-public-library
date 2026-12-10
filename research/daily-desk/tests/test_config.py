"""Tests for how the desk finds its settings: shipped starters, personal overrides, optional vault folders."""
import json
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import activity  # noqa: E402
import common  # noqa: E402
import desk_io  # noqa: E402


@pytest.fixture
def cfg(monkeypatch):
    """A clean config with nothing optional set, regardless of any personal-config.json on this machine."""
    fresh = dict(common.DEFAULT_CONFIG)
    monkeypatch.setattr(common, "CONFIG", fresh)
    return fresh


@pytest.fixture
def shipped_only(tmp_path_factory, monkeypatch):
    """Only the shipped starter files, so a personal-profile.json on this machine cannot change the result."""
    root = tmp_path_factory.mktemp("desk")
    (root / "profile.json").write_bytes((BIN / "profile.json").read_bytes())
    monkeypatch.setattr(common, "ROOT", root)


def test_shipped_starters_are_neutral_and_valid():
    for name in ("profile", "queries", "sources", "config.example"):
        text = (BIN / f"{name}.json").read_text(encoding="utf-8")
        json.loads(text)
        for word in ("Kin" + "sy", "Pediatrics", "Per" + "Spectrum", "SH" + "IFT", "Hop" + "kins", "j" + "hu.edu", "C:/" + "Users"):
            assert word not in text, (name, word)


def test_example_config_covers_every_default_key():
    example = json.loads((BIN / "config.example.json").read_text(encoding="utf-8"))
    assert set(common.DEFAULT_CONFIG) <= set(example)


def test_personal_file_wins_over_the_shipped_one(tmp_path, monkeypatch):
    (tmp_path / "queries.json").write_text('{"queries": ["shipped"]}', encoding="utf-8")
    monkeypatch.setattr(common, "ROOT", tmp_path)
    assert common.load_json_config("queries") == {"queries": ["shipped"]}
    (tmp_path / "personal-queries.json").write_text('{"queries": ["mine"]}', encoding="utf-8")
    assert common.load_json_config("queries") == {"queries": ["mine"]}


def test_vault_folders_are_off_until_a_vault_is_set(cfg, tmp_path):
    cfg["contextsFolder"] = "Contexts"
    assert common.vault_path("contextsFolder") is None
    cfg["vaultPath"] = str(tmp_path)
    assert common.vault_path("contextsFolder") == tmp_path / "Contexts"
    cfg["contextsFolder"] = str(tmp_path / "elsewhere")
    assert common.vault_path("contextsFolder") == tmp_path / "elsewhere"
    assert common.vault_path("literaturePapersFolder") is None


def test_home_shortcut_is_expanded(cfg, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    cfg["outputDir"] = "~/pages"
    assert common.config_path("outputDir") == tmp_path / "pages"


def test_activity_is_zero_without_a_vault(cfg, shipped_only):
    result = activity.project_activity("2026-12-10")
    assert result and all(v == {"sessions": 0, "bonus": 0.0} for v in result.values())


def test_activity_counts_session_logs_when_configured(cfg, shipped_only, tmp_path):
    day = tmp_path / "Logs" / "2026-12-09"
    day.mkdir(parents=True)
    (day / "a.md").write_text("worked on the example project today", encoding="utf-8")
    cfg.update({"vaultPath": str(tmp_path), "sessionLogsFolder": "Logs"})
    result = activity.project_activity("2026-12-10")
    assert result["Example project"]["sessions"] == 1 and result["Example project"]["bonus"] > 0


def test_old_pages_get_a_relative_link_and_new_pages_win(tmp_path, monkeypatch):
    old, new = tmp_path / "old", tmp_path / "old" / "Desk"
    new.mkdir(parents=True)
    (old / "2026-10-20.html").write_text("x", encoding="utf-8")
    (old / "2026-10-22.html").write_text("x", encoding="utf-8")
    (new / "2026-10-22.html").write_text("x", encoding="utf-8")
    monkeypatch.setattr(desk_io, "BRIEF_DIR", old)
    monkeypatch.setattr(desk_io, "DESK_DIR", new)
    assert desk_io.scan_days() == {"2026-10-20": "../2026-10-20.html", "2026-10-22": "2026-10-22.html"}


def test_no_old_pages_configured_is_fine(tmp_path, monkeypatch):
    monkeypatch.setattr(desk_io, "BRIEF_DIR", None)
    monkeypatch.setattr(desk_io, "DESK_DIR", tmp_path)
    assert desk_io.scan_days() == {}
