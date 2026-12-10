"""Tests for the raw-transcript archive script (needs bash)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "archive-transcript.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not available")


def run(slug, env_extra, text="Sam: hello\n"):
    env = {k: v for k, v in os.environ.items() if k != "RAW_TRANSCRIPTS_DIR"}
    env.update(env_extra)
    return subprocess.run(  # noqa: S603
        [BASH, str(SCRIPT), slug], input=text, capture_output=True,
        text=True, env=env, encoding="utf-8", check=False)


def test_writes_into_raw_transcripts_dir(tmp_path):
    r = run("team-sync-notes", {"RAW_TRANSCRIPTS_DIR": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    files = list(tmp_path.glob("*-team-sync-notes-raw.md"))
    assert len(files) == 1
    body = files[0].read_text(encoding="utf-8")
    assert body.startswith("---\ncaptured:") and "Sam: hello" in body


def test_legacy_obsidian_resources_variable(tmp_path):
    r = run("legacy-path-check", {"OBSIDIAN_RESOURCES": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    assert list((tmp_path / "Raw Transcripts").glob("*-legacy-path-check-raw.md"))


def test_bad_slug_is_refused(tmp_path):
    r = run("Bad_Slug", {"RAW_TRANSCRIPTS_DIR": str(tmp_path)})
    assert r.returncode == 2
    assert not list(tmp_path.iterdir())
