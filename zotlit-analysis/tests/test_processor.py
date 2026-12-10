"""Tests for the ZotLit processor's Claude port: how it calls Claude, and when it may call it at all."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import processor  # noqa: E402

NOTE = "---\ntitle: A Paper\ncitekey: {key}\nzotero-key: ZK1\n---\n\n%%/zt-managed%%\n"


@pytest.fixture
def wf(tmp_path):
    vault = tmp_path / "vault"
    (vault / "05-Literature" / "Papers").mkdir(parents=True)
    data = tmp_path / "data"
    cfg = {"vaultPath": str(vault), "literatureFolder": "05-Literature/Papers", "dataDir": str(data),
           "stateFile": str(data / "state.json"), "logFile": str(data / "workflow.log"),
           "claudeExecutable": "claude", "model": "sonnet", "automaticModel": "sonnet"}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    w = processor.Workflow(tmp_path / "config.json")
    w.state["seededAt"] = "2026-01-01T00:00:00+00:00"
    w.resolve_claude = lambda: "claude"
    return w


def note(wf, key):
    path = wf.literature / f"{key}.md"
    path.write_text(NOTE.format(key=key), encoding="utf-8")
    return path


def log_events(wf):
    return [json.loads(line) for line in wf.log_path.read_text(encoding="utf-8").splitlines()]


def test_trim_to_markdown_drops_a_preface():
    assert processor.trim_to_markdown("Sure, here it is:\n\n## Paper ranking\nx") == "## Paper ranking\nx"
    assert processor.trim_to_markdown("no headings") == "no headings"


def test_run_claude_uses_the_skill_on_sonnet_read_only_in_the_vault(wf, monkeypatch):
    seen = {}

    def fake_run(command, **kw):
        prompt_file = command[command.index("--append-system-prompt-file") + 1]
        seen.update(command=command, cwd=kw["cwd"], file=prompt_file,
                    text=Path(prompt_file).read_text(encoding="utf-8"))
        return subprocess.CompletedProcess(command, 0, "Preface\n## Paper ranking\nok", "")

    monkeypatch.setattr(processor.subprocess, "run", fake_run)
    out = wf.run_claude("fast", "Do the fast analysis.", "PAPER TEXT 123")
    cmd = seen["command"]
    assert out == "## Paper ranking\nok"
    assert cmd[1:3] == ["-p", "/zotlit-analysis fast"]  # the slash command is what the usage dashboard credits
    assert cmd[cmd.index("--model") + 1] == "sonnet"
    assert cmd[cmd.index("--tools") + 1:] == ["Read", "Grep", "Glob"]  # nothing that can write or run commands
    assert "--strict-mcp-config" in cmd
    assert seen["cwd"] == str(wf.vault)
    assert "Do the fast analysis." in seen["text"] and "PAPER TEXT 123" in seen["text"]
    assert not Path(seen["file"]).exists()  # the paper text isn't left on disk


def test_run_claude_raises_on_failure_and_still_cleans_up(wf, monkeypatch):
    files = []

    def fake_run(command, **kw):
        files.append(command[command.index("--append-system-prompt-file") + 1])
        return subprocess.CompletedProcess(command, 1, "", "boom")

    monkeypatch.setattr(processor.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="Claude failed"):
        wf.run_claude("deep", "x", "y")
    assert not Path(files[0]).exists()


@pytest.mark.parametrize("status", ["failed", "processing"])
def test_automatic_runs_never_retry_a_failed_paper(wf, monkeypatch, status):
    path = note(wf, "bad2026paper")
    wf.state["items"]["bad2026paper"] = {"status": status}
    monkeypatch.setattr(wf, "invoke_model", lambda *a: pytest.fail("model must not be called"))
    assert wf.process(path, auto=True) == 0
    assert log_events(wf)[-1]["reason"] == f"auto_no_retry_{status}"


def test_manual_process_still_retries_a_failed_paper(wf):
    path = note(wf, "bad2026paper")
    wf.state["items"]["bad2026paper"] = {"status": "failed"}
    assert wf.process(path) == 2  # passed the gate; stops only because the test note links no PDF
    assert log_events(wf)[-1]["event"] == "process_deferred"


def test_preexisting_notes_are_never_analyzed(wf, monkeypatch):
    path = note(wf, "old2020paper")
    wf.state["items"]["old2020paper"] = {"status": "preexisting"}
    monkeypatch.setattr(wf, "invoke_model", lambda *a: pytest.fail("model must not be called"))
    assert wf.process(path, auto=True) == 0
    assert log_events(wf)[-1]["reason"] == "state_preexisting"


def test_shipped_config_is_all_sonnet_and_has_no_codex():
    """The template (config.example.json) is what other people copy; keep it Sonnet-only."""
    cfg = json.loads((BIN / "config.example.json").read_text(encoding="utf-8"))
    assert {cfg[k] for k in cfg if k.lower().endswith("model")} == {"sonnet"}
    assert "codex" not in json.dumps(cfg).lower()
    source = (BIN / "processor.py").read_text(encoding="utf-8").lower()
    assert source.count("codex") == 1  # only the "moved from Codex" note in the docstring


def test_ranking_section_is_rebuilt_without_stray_lines():
    raw = ("## Paper ranking\n\n`Composite: 9/18 (50%)` · x\n\nCorrection to the line above: it is 6/18.\n\n"
           "`Composite: 6/18 (33%)`\n\n- **Relevance — 1/3:** a.\n- **Importance — 1/3:** b.\n"
           "- Novelty - 1/3: c.\n## At a glance\n\n- rest")
    out = processor.Workflow.normalize_ranking(raw)
    head = out.split("## At a glance")[0]
    assert "Correction" not in head and head.count("Composite:") == 1
    assert "`Composite: 6/18 (33%)` · `Relevance: 1/3` · `Importance: 1/3` · `Novelty: 1/3`" in head
    assert "- **Novelty — 1/3:** c." in head and out.endswith("## At a glance\n\n- rest")


def test_payload_uses_configured_guidance_and_context_folder(wf):
    (wf.vault / "Guide.md").write_text("Be brief.", encoding="utf-8")
    (wf.vault / "Ctx").mkdir()
    (wf.vault / "Ctx" / "Proj.md").write_text("x", encoding="utf-8")
    wf.config["guidanceFiles"] = [{"path": "Guide.md", "heading": "Preferences"}, "Missing.md"]
    wf.project_context_folder = "Ctx"
    out = wf.build_payload("k", "z", "T", Path("a.pdf"), "h", "BODY", [], "fast")
    assert "# Preferences\nBe brief." in out
    assert "# Guidance: Missing.md\nMissing.md was not found." in out
    assert "# Available project context notes\n- [[Ctx/Proj]]" in out


def test_payload_without_optional_config_has_no_guidance_sections(wf):
    out = wf.build_payload("k", "z", "T", Path("a.pdf"), "h", "BODY", [], "fast")
    assert out.startswith("# Processing metadata") and out.endswith("# PDF text\nBODY\n")
    assert "# Guidance" not in out and "Available project context notes" not in out


def test_missing_config_points_at_setup(tmp_path):
    with pytest.raises(SystemExit) as err:
        processor.Workflow(tmp_path / "nope.json")
    assert "SETUP.md" in str(err.value)


def test_paths_accept_a_home_shortcut(wf, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert wf.resolve_local("~/zotlit-data") == tmp_path / "zotlit-data"


def test_managed_region_is_stripped_only_under_the_literature_folder(wf):
    assert wf.literature_root == "05-Literature"
    other = wf.vault / "Notes"
    other.mkdir()
    (wf.literature / "b.md").write_text("keep\n%%zt-managed%%secret%%/zt-managed%%\n", encoding="utf-8")
    (other / "c.md").write_text("keep\n%%zt-managed%%shown%%/zt-managed%%\n", encoding="utf-8")
    got = {p.name: text for p, text in wf.context_candidates(wf.literature / "a.md", ["05-Literature", "Notes"])}
    assert "secret" not in got["b.md"] and "shown" in got["c.md"]
