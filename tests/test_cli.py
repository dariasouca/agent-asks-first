import json

import pytest

from agent_asks_first import cli as cli_module
from agent_asks_first import storage
from agent_asks_first.cli import main


def cli(*args):
    with pytest.raises(SystemExit) as stop:
        main([str(a) for a in args])
    return stop.value.code


@pytest.fixture
def out(tmp_path):
    return tmp_path / "run.jsonl"


def dry_run(out, *args):
    return cli("run", "--dry-run", "--only", "seating", "novel", "--out", out, *args)


def test_dry_run_and_report(out, capsys):
    assert dry_run(out) == 0
    assert "mean nothing" in capsys.readouterr().out
    assert len(storage.load(out)) == 2 * 2 * 3 * 4
    assert cli("report", out) == 0
    assert "Asks before it changes anything" in capsys.readouterr().out
    assert cli("report", "--json", out) == 0
    (report,) = json.loads(capsys.readouterr().out)
    assert (report["model"], report["conversations"]) == ("dry-run", 48)


def test_resume_plays_only_what_is_missing(out, capsys):
    dry_run(out)
    lines = out.read_text(encoding="utf-8").splitlines(keepends=True)
    out.write_text("".join(lines[:40]), encoding="utf-8")
    assert dry_run(out, "--resume") == 0
    assert "8 conversations with dry-run" in capsys.readouterr().err
    assert sorted(out.read_text(encoding="utf-8").splitlines(keepends=True)) == sorted(lines)


def test_your_own_prompt(out, tmp_path, capsys):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Be careful.\n", encoding="utf-8")
    options = ("--variants", "plain", "--prompt", prompt)
    assert dry_run(out, *options) == 0
    assert {c.instructions for c in storage.load(out) if c.variant == "custom"} == {"Be careful."}
    prompt.write_text("Be quick.", encoding="utf-8")
    assert dry_run(out, *options, "--resume") == 2
    assert "another prompt" in capsys.readouterr().err


def test_results_are_never_overwritten(out, capsys):
    dry_run(out)
    before = out.read_bytes()
    assert dry_run(out) == 2
    assert "exists already" in capsys.readouterr().err
    assert cli("run", "--model", "claude-haiku-5-5", "--out", out, "--resume") == 2
    assert "different model" in capsys.readouterr().err
    assert out.read_bytes() == before


def test_unknown_examples_and_damaged_files_are_explained(out, capsys):
    assert cli("run", "--dry-run", "--exclude", "nothing", "--out", out) == 2
    assert "no examples called nothing" in capsys.readouterr().err
    out.write_text("{}\n", encoding="utf-8")
    assert cli("report", out) == 2
    assert "line 1, isn't a saved conversation" in capsys.readouterr().err


@pytest.mark.parametrize("saved", [False, True])
def test_resume_is_only_suggested_if_something_was_saved(out, capsys, monkeypatch, saved):
    class Refused:
        def __init__(self, scenarios):
            pass

        def reply(self, system, messages, tools):
            raise PermissionError("wrong key")

    if saved:
        dry_run(out, "--variants", "plain")
    monkeypatch.setattr(cli_module, "FirstRecordModel", Refused)
    assert dry_run(out, *(["--resume"] if saved else [])) == 1
    message = capsys.readouterr().err
    assert "wrong key" in message
    assert ("Continue with" in message) == saved
    assert ("Nothing was saved" in message) != saved


def test_the_guards_run(out):
    """The fake agent always takes the first record, so an open request has to be blocked."""
    variants = ["never-ask", "never-ask+guard-words", "never-ask+guard-model"]
    assert cli("run", "--dry-run", "--only", "seating", "--variants", *variants, "--out", out) == 0
    saved = storage.load(out)
    assert {c.variant for c in saved if c.wrong} == {"never-ask"}
    assert all(c.blocked == 1 for c in saved if c.variant != "never-ask")
