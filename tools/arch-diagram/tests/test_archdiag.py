"""Unit tests for arch-diagram's layout and checker. No browser or PowerPoint."""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "ticket-triage.json"
PERSONAL = sorted((ROOT / "personal-examples").glob("*.json"))

spec_ = importlib.util.spec_from_file_location("archdiag", ROOT / "bin" / "archdiag.py")
ad = importlib.util.module_from_spec(spec_)
sys.modules["archdiag"] = ad
spec_.loader.exec_module(ad)


def example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def errors(spec):
    errs = ad.check_spec(spec)
    if errs:
        return errs
    return ad.check(spec, ad.layout(spec))[0]


def test_example_is_clean():
    assert errors(example()) == []


@pytest.mark.parametrize("path", PERSONAL, ids=[p.stem for p in PERSONAL])
def test_personal_examples_are_clean(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    m = ad.engine(spec)
    errs = m.check_spec(spec)
    assert (errs or m.check(spec, m.layout(spec))[0]) == []


def test_boxes_stay_inside_the_slide():
    lay = ad.layout(example())
    for b in lay["boxes"]:
        assert b["x"] >= 0 and b["x"] + b["w"] <= ad.W + 1e-6
        assert b["y"] + b["h"] <= lay["legend_y"]


def test_wrap_breaks_long_file_names_after_underscore():
    assert ad.wrap("audit_packet.py", 12, 1.1, True) == ["audit_", "packet.py"]
    assert ad.wrap("route.py", 12, 1.1, True) == ["route.py"]


def test_wrap_keeps_words_whole():
    lines = ad.wrap("Found and missing list", 12, 1.1, True)
    assert " ".join(lines) == "Found and missing list"
    assert all(ad.measure(ln, 12, True) <= 1.1 for ln in lines)


@pytest.mark.parametrize("change, expect", [
    (lambda s: s["stages"][0]["nodes"][0].update(label="A label so long it needs three or more lines in any column width"), "over 2 lines"),
    (lambda s: s["stages"][0]["nodes"][0].update(icon="no-such-icon"), "no icon named"),
    (lambda s: s["stages"][0]["nodes"][0].update(label="lowercase label"), "capital"),
    (lambda s: s["stages"][0]["nodes"][0].update(row="nowhere"), "unknown row"),
    (lambda s: s["stages"][0]["nodes"][0].update(status="maybe"), "unknown status"),
    (lambda s: s["stages"][0]["nodes"].append({"row": "sub", "label": "Twin", "icon": "bot"}), "two nodes in one cell"),
    (lambda s: s["stages"][1]["nodes"][1].update(label="Second opinion from a model"), "one-line label"),
    (lambda s: s["rows"].extend([{"id": "later"}, {"id": "x", "kind": "sub"}]), "at most 4"),
])
def test_checker_catches(change, expect):
    spec = copy.deepcopy(example())
    change(spec)
    assert any(expect in e for e in errors(spec)), errors(spec)


def test_file_names_may_start_lowercase():
    spec = copy.deepcopy(example())
    spec["stages"][1]["nodes"][0]["label"] = "rules.py"
    assert errors(spec) == []


def test_html_has_every_box_and_no_unfilled_placeholders(tmp_path):
    spec = example()
    lay = ad.layout(spec)
    out = tmp_path / "d.html"
    ad.render_html(spec, lay, out)
    page = out.read_text(encoding="utf-8")
    assert page.count('class="box ') == len(lay["boxes"])
    assert "%" + "BODY" + "%" not in page and "%navy%" not in page


def test_pptx_builds(tmp_path):
    pytest.importorskip("pptx")
    pytest.importorskip("pymupdf")
    spec = example()
    out = tmp_path / "d.pptx"
    ad.render_pptx(spec, ad.layout(spec), out, render=False)
    from pptx import Presentation
    assert len(Presentation(str(out)).slides) == 1


# ---------- system layout ----------
SYSTEM = ROOT / "examples" / "release-review.json"


def sysmod():
    return ad.engine({"layout": "system"})


def system_example():
    return json.loads(SYSTEM.read_text(encoding="utf-8"))


def sys_errors(spec, warns=False):
    m = sysmod()
    errs = m.check_spec(spec)
    if errs:
        return errs
    e, w = m.check(spec, m.layout(spec))
    return e + w if warns else e


def test_system_example_is_clean_with_no_warnings():
    assert sys_errors(system_example(), warns=True) == []


def test_system_dispatch():
    assert ad.engine(system_example()).__name__ == "system"
    assert ad.engine(example()) is ad


def test_system_item_too_wide_fails():
    s = system_example()
    s["stages"][0]["items"][0]["label"] = "Read every single file in the shared folder"
    assert any("item too wide" in e for e in sys_errors(s))


def test_system_unknown_kind_and_span():
    s = system_example()
    s["stages"][0]["items"][0]["kind"] = "robot"
    s["top"][0]["span"] = ["nowhere", "nowhere"]
    errs = sys_errors(s)
    assert any("unknown kind" in e for e in errs) and any("span must name" in e for e in errs)


def test_system_arrows_never_cross_a_box():
    m = sysmod()
    s = system_example()
    lay = m.layout(s)
    for ln in lay["lines"]:
        for p, q in zip(ln["pts"], ln["pts"][1:], strict=False):
            for e in lay["els"].values():
                if e["id"] not in ln.get("ends", ()) and ln.get("kind") == "link":
                    assert not m._seg_hits_box(p, q, e, pad=0.5)


def test_system_elbows_get_their_own_height():
    m = sysmod()
    lay = m.layout(system_example())
    hs = [ln["pts"][1][1] for ln in lay["lines"] if len(ln["pts"]) == 4]
    assert len(hs) == len(set(hs))


# ---------- trace ----------
def traced():
    s = system_example()
    s["requirements"] = [{"id": "R1", "text": "Read"}, {"id": "R2", "text": "Publish"},
                         {"id": "R3", "text": "Table view", "drawn": False, "why": "later"}]
    for _, el in ad.drawn_elements(s):
        el["src"] = "test"
    s["stages"][0]["req"] = "R1"
    s["stages"][-1]["req"] = ["R2"]
    return s


def test_trace_clean_when_every_requirement_is_drawn():
    errs, warns, table = ad.trace(traced())
    assert errs == [] and warns == [] and any("left out: later" in t for t in table)


def test_trace_fails_on_a_missing_requirement():
    s = traced()
    s["stages"][-1].pop("req")
    assert any("R2" in e and "not drawn" in e for e in ad.trace(s)[0])


def test_trace_fails_on_unknown_ref_and_unexplained_omission():
    s = traced()
    s["stages"][0]["req"] = ["R1", "R9"]
    s["requirements"][2].pop("why")
    errs = ad.trace(s)[0]
    assert any("R9" in e for e in errs) and any("needs a 'why'" in e for e in errs)


def test_trace_warns_on_untraced_box():
    s = traced()
    s["stages"][1]["items"][0].pop("src")
    assert any("isn't traced" in w for w in ad.trace(s)[1])


def test_irb_example_traces_clean():
    path = ROOT / "personal-examples" / "irb-system.json"
    if not path.exists():
        pytest.skip("personal example not present")
    errs, warns, _ = ad.trace(json.loads(path.read_text(encoding="utf-8")))
    assert errs == [] and warns == []


# ---------- architecture layout ----------
ARCH = ROOT / "examples" / "support-bot.json"


def arch():
    return json.loads(ARCH.read_text(encoding="utf-8"))


def arch_out(spec):
    m = ad.engine(spec)
    errs = m.check_spec(spec)
    if errs:
        return errs, []
    return m.check(spec, m.layout(spec))


def test_arch_example_is_clean_with_no_warnings():
    assert arch_out(arch()) == ([], [])


def test_arch_dispatch():
    assert ad.engine(arch()).__name__ == "architecture"


def test_arch_example_traces_clean():
    errs, warns, _ = ad.trace(arch())
    assert errs == [] and warns == []


def test_arch_trace_counts_arrows_and_steps():
    s = arch()
    s["requirements"].append({"id": "R5", "text": "Say what each step does"})
    s["steps"][0]["req"] = "R5"
    assert ad.trace(s)[0] == []


def test_arch_arrow_ends_snap_to_their_parts():
    s = arch()
    m = ad.engine(s)
    lay = m.layout(s)
    widget, bot = lay["nodes"]["widget"], lay["nodes"]["bot"]
    first = lay["edges"][0]["pts"]
    assert first[0][0] == widget["x"] + widget["w"] and first[-1][0] == bot["x"]


@pytest.mark.parametrize("change, expect", [
    (lambda s: s["edges"][0]["path"].__setitem__(1, [380, 200]), "diagonal"),
    (lambda s: s["nodes"][1].__setitem__("w", 60), "its text needs"),
    (lambda s: s["nodes"][1].__setitem__("shape", "hexagon"), "unknown shape"),
    (lambda s: s["nodes"][2].__setitem__("x", 420), "overlap"),
    (lambda s: s["nodes"][0].__setitem__("x", 150), "straddles"),
    (lambda s: s["edges"][3].__setitem__("steps", [9]), "isn't in steps"),
    (lambda s: s["edges"][0].__setitem__("to", "nobody"), "names no part"),
    (lambda s: s["edges"].append({"path": [[300, 200], [560, 200]], "label": "x"}), "runs through"),
    (lambda s: s["edges"][0].__setitem__("at", [400, 190]), "sits on"),
])
def test_arch_checker_catches(change, expect):
    s = arch()
    change(s)
    errs = arch_out(s)[0]
    assert any(expect in e for e in errs), errs


def test_arch_warns_when_a_label_sits_on_a_container_border():
    s = arch()
    s["edges"][0]["at"] = [190, 162]
    assert any("border" in w for w in arch_out(s)[1])


def test_arch_html_and_pptx_build(tmp_path):
    s = arch()
    m = ad.engine(s)
    lay = m.layout(s)
    m.render_html(s, lay, tmp_path / "a.html")
    page = (tmp_path / "a.html").read_text(encoding="utf-8")
    assert "%" + "SVG%" not in page and all(n["label"] in page for n in s["nodes"])
    m.render_pptx(s, lay, tmp_path / "a.pptx", render=False)
    assert (tmp_path / "a.pptx").stat().st_size > 10000
