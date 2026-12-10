"""Unit tests for video-voodoo's pure helpers. No ffmpeg or network."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "bin"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "demo-walkthrough.json"
PERSONAL = sorted((Path(__file__).resolve().parents[1] / "personal-examples").glob("*.json"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, BIN / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


build = load("build")
frames = load("frames")


def test_srt_time():
    assert build.srt_time(0) == "00:00:00,000"
    assert build.srt_time(3661.5) == "01:01:01,500"
    assert build.srt_time(59.9996) == "00:01:00,000"


def test_wrap_by_width():
    assert build.wrap(len, "aa bb cc dd", 5) == ["aa bb", "cc dd"]
    assert build.wrap(len, "averyveryverylongword x", 5) == ["averyveryverylongword", "x"]
    assert build.wrap(len, "", 5) == []


def test_split_caption_prefers_punctuation():
    short = "Short line."
    assert build.split_caption(short) == [short]
    long = "It helps a reviewer with a first-pass check, and the decision about whether the report is ready stays put."
    parts = build.split_caption(long)
    assert len(parts) == 2 and " ".join(parts) == long
    assert parts[0].endswith(",")


def test_lay_out_lines_and_read_time():
    cues, total = build.lay_out_lines([2.0, 3.0])
    assert cues[0] == (build.LEAD, build.LEAD + 2.0)
    assert cues[1][0] == pytest.approx(build.LEAD + 2.0 + build.GAP)
    assert total == pytest.approx(build.LEAD + 5.0 + build.GAP + build.TAIL)
    assert build.read_time("hi") == build.READ_MIN
    assert build.read_time("x" * 60) == pytest.approx(60 / build.READ_CPS)


def test_clip_timing():
    assert build.clip_timing(5, 10, 0) == (1.0, 10)          # never slowed down
    speed, length = build.clip_timing(40, 10, 0)
    assert speed == 4.0 and length == pytest.approx(10)
    speed, _ = build.clip_timing(400, 10, 0)
    assert speed == 8.0                                       # capped


def test_step_label():
    steps = ["A", "B"]
    assert build.step_label({"step": "B"}, steps) == ("STEP 2 OF 2", "B")
    assert build.step_label({"step": "X", "follow": 3}, steps) == ("FOLLOW-UP 3", "X")
    assert build.step_label({}, steps) is None
    with pytest.raises(ValueError):
        build.step_label({"step": "C"}, steps)


def test_to_out_maps_crop_to_frame():
    assert build.to_out((100, 50, 960, 540), (100, 50, 1060, 590)) == (0, 0, 1920, 1080)


def test_example_spec_is_valid():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert build.validate(spec) == []


@pytest.mark.parametrize("path", PERSONAL, ids=lambda p: p.name)
def test_personal_example_specs_are_valid(path):
    """The owner's own specs, when present (they are not in the public copy)."""
    spec = json.loads(path.read_text(encoding="utf-8"))
    assert build.validate(spec) == []


def test_validate_catches_problems():
    spec = {"source": "x.mp4", "segments": {
        "a": {"kind": "still", "crop": [0, 0, 100, 100], "narration": ["hi"]},
        "b": {"kind": "clip", "crop": "nope", "narration": []},
        "c": {"kind": "card", "step": "Z", "narration": ["x"]}},
        "versions": {"v": {"segments": ["a", "c", "missing"], "steps": []}}}
    errs = "\n".join(build.validate(spec))
    for needle in ("a: a still needs t", "not 16:9", "b: needs at least one narration", "b: a clip needs ranges",
                   "unknown crop preset", "unknown segment missing", "step 'Z' missing", "needs an output"):
        assert needle in errs


def test_flagged_ranges():
    assert frames.flagged_ranges([0, 20, 20, 0, 0, 30], 12, 10) == [(0.1, 0.3), (0.5, 0.6)]
    assert frames.flagged_ranges([0, 0], 12, 10) == []


def test_parse_defaults():
    args = build.parse(["s.json", "full"])
    assert (args.audio, args.captions, args.voice, args.rate) == ("on", "on", build.DEFAULT_VOICE, "+10%")
    assert build.parse(["s.json", "full", "--audio", "off"]).audio == "off"
