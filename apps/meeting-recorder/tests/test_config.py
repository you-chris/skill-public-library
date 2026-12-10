"""The recorder's config: defaults need no vault and no Claude, and a personal config is honoured."""
import importlib.util
import json
import shutil
from pathlib import Path

APP = Path(__file__).resolve().parent.parent


def load_config(tmp_path: Path, personal: dict | None = None):
    for name in ("config.py", "config.example.json", "companion-prompt.default.md"):
        shutil.copy(APP / name, tmp_path / name)
    if personal is not None:
        (tmp_path / "personal-config.json").write_text(json.dumps(personal), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("recorder_config", tmp_path / "config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_defaults_need_no_vault_and_no_auto_note(tmp_path):
    cfg = load_config(tmp_path)
    assert cfg.VAULT_ROOT is None
    assert cfg.RAW_TRANSCRIPTS_DIR is None
    assert cfg.AUTO_NOTE is False
    assert cfg.USER_NAME == "the user"
    assert not cfg.MENTION_RE.search("anything at all")


def test_default_prompt_has_no_leftover_placeholders(tmp_path):
    prompt = load_config(tmp_path).companion_prompt()
    assert "{{" not in prompt
    assert "the user's live meeting companion" in prompt


def test_personal_config_wins(tmp_path):
    cfg = load_config(tmp_path, {
        "userName": "Sam", "mentionNames": ["sam", "sammy"], "vaultRoot": str(tmp_path),
        "rawTranscriptsDir": str(tmp_path / "raw"), "autoNote": True, "jargonHint": "ProjectX",
    })
    assert cfg.USER_NAME == "Sam"
    assert cfg.MENTION_RE.search("hi Sammy")
    assert cfg.AUTO_NOTE is True
    prompt = cfg.companion_prompt()
    assert "Sam's live meeting companion" in prompt and "ProjectX" in prompt and "notes folder" in prompt


def test_auto_note_needs_both_folders(tmp_path):
    assert load_config(tmp_path, {"autoNote": True}).AUTO_NOTE is False
