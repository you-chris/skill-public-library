"""Tests for linkedin-post's preview and carousel (config-driven, no personal files needed)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "bin"
SKILL = BIN.parent


def load_preview(monkeypatch, tmp_path, config):
    """Import preview.py with a chosen config by pointing it at a scratch copy of the skill."""
    scratch = tmp_path / "skill"
    (scratch / "bin").mkdir(parents=True)
    (scratch / "bin" / "preview.py").write_text((BIN / "preview.py").read_text(encoding="utf-8"), encoding="utf-8")
    if config is not None:
        (scratch / "personal-config.json").write_text(json.dumps(config), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("preview_under_test", scratch / "bin" / "preview.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shipped_example_config_is_neutral():
    cfg = json.loads((SKILL / "config.example.json").read_text(encoding="utf-8"))
    assert cfg["name"] == "Your Name"
    assert set(cfg) >= {"name", "headline", "headshot", "vaultPath", "draftsFolder"}


def test_personal_config_overrides(monkeypatch, tmp_path):
    mod = load_preview(monkeypatch, tmp_path, {"name": "Sam Example", "headline": "Researcher",
                                               "vaultPath": str(tmp_path)})
    assert mod.NAME == "Sam Example"
    assert tmp_path == mod.VAULT  # noqa: SIM300


def test_missing_config_exits(monkeypatch, tmp_path):
    with pytest.raises(SystemExit):
        load_preview(monkeypatch, tmp_path, None)


def test_post_text_and_photo_paths(monkeypatch, tmp_path):
    (tmp_path / "pic.png").write_bytes(b"x")
    mod = load_preview(monkeypatch, tmp_path, {"vaultPath": str(tmp_path)})
    md = "---\nphotos:\n  - [[pic.png]]\n  - [[gone.png]]\n---\n```\nHello #world\n```\n"
    assert mod.post_text(md) == "Hello #world"
    assert mod.photo_paths(md) == [tmp_path / "pic.png"]


def test_main_writes_html(monkeypatch, tmp_path):
    mod = load_preview(monkeypatch, tmp_path, {"name": "Sam Example", "vaultPath": str(tmp_path)})
    draft = tmp_path / "draft.md"
    draft.write_text("```\nA post with a link https://example.org #tag\n```\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["preview.py", str(draft)])
    monkeypatch.setattr(mod.tempfile, "gettempdir", lambda: str(tmp_path))
    mod.main()
    out = tmp_path / "linkedin-preview" / "draft.html"
    assert out.exists() and "Sam Example" in out.read_text(encoding="utf-8")
