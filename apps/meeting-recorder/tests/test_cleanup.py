import importlib.util
import os
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cleanup_audio", APP / "cleanup_audio.py")
cleanup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleanup)


def session(root: Path, name: str, transcript: str | None, audio=("mic.wav", "system.wav")):
    d = root / name
    d.mkdir(parents=True)
    for a in audio:
        (d / a).write_bytes(b"x" * 10)
    (d / "notes.md").write_text("keep me")
    if transcript is not None:
        (d / "transcript.md").write_text(transcript)
    return d


def day(offset: int) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - offset * 86400))


def test_old_meeting_with_transcript_loses_only_audio(tmp_path):
    d = session(tmp_path, f"Sync_{day(30)}_10-00-00", "t" * 300)
    doomed, kept = cleanup.plan(tmp_path, 14)
    assert sorted(f.name for f in doomed) == ["mic.wav", "system.wav"] and kept == []
    assert all(f.parent == d for f in doomed)


def test_recent_meeting_is_kept(tmp_path):
    session(tmp_path, f"{day(3)}_Sync_10-00-00", "t" * 300)
    assert cleanup.plan(tmp_path, 14) == ([], [])


def test_old_meeting_without_usable_transcript_keeps_audio(tmp_path):
    session(tmp_path, f"A_{day(40)}_10-00-00", None)
    session(tmp_path, f"B_{day(40)}_11-00-00", "tiny")
    doomed, kept = cleanup.plan(tmp_path, 14)
    assert doomed == [] and len(kept) == 2


def test_nested_upload_folders_and_other_formats(tmp_path):
    session(tmp_path / "uploads", f"call_{day(60)}_09-00-00", "t" * 300, audio=("call.m4a",))
    doomed, _ = cleanup.plan(tmp_path, 14)
    assert [f.name for f in doomed] == ["call.m4a"]


def test_date_from_name_beats_file_time(tmp_path):
    d = session(tmp_path, f"x_{day(30)}_10-00-00", "t" * 300)
    os.utime(d / "mic.wav", None)  # file touched just now; the meeting date still decides
    assert len(cleanup.plan(tmp_path, 14)[0]) == 2
