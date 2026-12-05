import json
import subprocess

import pytest

from promptx import backends
from promptx.backends import BackendError, ClaudeCodeBackend
from promptx.prompts import render_transcript
from promptx.session import DELEGATE, Session, clean_xml, resolve_answer, xml_problem


class FakeBackend:
    name = "fake"

    def __init__(self, rounds, final="<prompt><task>x</task></prompt>"):
        self.rounds = list(rounds)
        self.final = final
        self.calls = []

    def ask_json(self, system, user, schema):
        self.calls.append(("json", system, user))
        return self.rounds.pop(0)

    def ask_text(self, system, user):
        self.calls.append(("text", system, user))
        return self.final


def q(text, options=()):
    return {"question": text, "why": "because", "options": list(options)}


def test_interview_flow_and_generation():
    fb = FakeBackend(
        [
            {"done": False, "understanding": "weather app", "questions": [q("Which Django version?", ["5.1", "4.2 LTS"])]},
            {"done": True, "understanding": "done", "questions": []},
        ],
        final="```xml\n<prompt><task>Build it</task></prompt>\n```",
    )
    s = Session(idea="weather app in Django", backend=fb)
    r1 = s.next_round()
    assert not r1.done and r1.questions[0].options == ["5.1", "4.2 LTS"]
    s.answer(r1.questions[0], resolve_answer("1", r1.questions[0].options))
    assert s.next_round().done
    assert s.generate() == "<prompt><task>Build it</task></prompt>"
    assert "<q>Which Django version?</q><a>5.1</a>" in fb.calls[-1][2]


def test_round_limit_and_repeat_filter():
    fb = FakeBackend([{"done": False, "understanding": "", "questions": [q("A?"), q("A?")]}])
    s = Session(idea="x", backend=fb, max_rounds=1)
    s.turns.append(("A?", "yes"))
    assert s.next_round().done  # only question was already answered
    assert s.next_round().done and len(fb.calls) == 1  # limit reached, no extra call


def test_revise_includes_feedback_and_draft():
    fb = FakeBackend([], final="<prompt><task>v2</task></prompt>")
    s = Session(idea="x", backend=fb)
    assert s.revise("<prompt><task>v1</task></prompt>", "use FastAPI") == "<prompt><task>v2</task></prompt>"
    user = fb.calls[-1][2]
    assert "<request>use FastAPI</request>" in user and "v1" in user


@pytest.mark.parametrize(
    "raw,expected",
    [("", DELEGATE), ("2", "b"), ("1, 3", "a; c"), ("4", "4"), ("Postgres please", "Postgres please")],
)
def test_resolve_answer(raw, expected):
    assert resolve_answer(raw, ["a", "b", "c"]) == expected


def test_clean_xml_and_validation():
    assert clean_xml("Sure!\n<prompt><a/></prompt>\nHope it helps") == "<prompt><a/></prompt>"
    assert xml_problem("<prompt><a/></prompt>") is None
    assert xml_problem("<prompt>a < b</prompt>") is not None


def test_render_transcript_empty():
    assert "(no questions asked yet)" in render_transcript("idea", [])


def _fake_run(payload, returncode=0, stderr=""):
    def run(cmd, **kwargs):
        run.cmd, run.kwargs = cmd, kwargs
        return subprocess.CompletedProcess(cmd, returncode, stdout=json.dumps(payload) if payload else "", stderr=stderr)
    return run


def test_claude_code_backend_json(monkeypatch):
    monkeypatch.setattr(backends.shutil, "which", lambda b: "/usr/bin/claude")
    run = _fake_run({"subtype": "success", "is_error": False, "result": "", "structured_output": {"done": True}})
    monkeypatch.setattr(backends.subprocess, "run", run)
    out = ClaudeCodeBackend(model="opus").ask_json("sys", "hello", {"type": "object"})
    assert out == {"done": True}
    assert run.cmd[:2] == ["/usr/bin/claude", "-p"]
    assert "--json-schema" in run.cmd and run.cmd[run.cmd.index("--model") + 1] == "opus"
    assert run.cmd[run.cmd.index("--tools") + 1] == ""
    assert run.kwargs["input"] == "hello"


def test_claude_code_backend_errors(monkeypatch):
    monkeypatch.setattr(backends.shutil, "which", lambda b: None)
    with pytest.raises(BackendError, match="not found"):
        ClaudeCodeBackend().ask_text("s", "u")

    monkeypatch.setattr(backends.shutil, "which", lambda b: "/usr/bin/claude")
    monkeypatch.setattr(backends.subprocess, "run", _fake_run({"subtype": "error_during_execution", "is_error": True, "result": "Not logged in"}))
    with pytest.raises(BackendError, match="Not logged in"):
        ClaudeCodeBackend().ask_text("s", "u")

    monkeypatch.setattr(backends.subprocess, "run", _fake_run(None, returncode=1, stderr="boom"))
    with pytest.raises(BackendError, match="boom"):
        ClaudeCodeBackend().ask_text("s", "u")


def test_menu_renders_brackets():
    from rich.console import Console

    from promptx.cli import MENU

    console = Console(record=True, width=80)
    console.print(MENU)
    assert "[c]opy  [r]evise  [s]ave  [v]iew  [q]uit" in console.export_text()
