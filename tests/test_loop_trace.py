"""Tests for the Loop trace contract (loop_trace.py)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import loop_trace
from loop_trace import emit_trace, make_trace, read_traces, validate_trace


def test_make_trace_defaults():
    trace = make_trace("ai-travel-card-agent", "operate", "agent.run.started")
    assert set(trace) == set(loop_trace.TRACE_FIELDS)
    assert len(trace["trace_id"]) == 32
    int(trace["trace_id"], 16)  # uuid4 hex
    assert trace["severity"] == "info"
    assert trace["payload"] == {}
    assert trace["timestamp"].endswith("Z")
    assert validate_trace(trace) is trace


def test_make_trace_explicit_fields():
    trace = make_trace("r", "verify", "check.done", severity="warning",
                       payload={"n": 1}, trace_id="abc",
                       timestamp="2026-12-31T04:00:00Z")
    assert trace == {
        "trace_id": "abc", "repo": "r", "pillar": "verify",
        "event": "check.done", "severity": "warning", "payload": {"n": 1},
        "timestamp": "2026-12-31T04:00:00Z",
    }


@pytest.mark.parametrize("kwargs", [
    {"pillar": "bogus"},
    {"severity": "bogus"},
    {"payload": ["not", "a", "dict"]},
    {"repo": ""},
    {"repo": "   "},
    {"event": ""},
    {"timestamp": "not-a-date"},
])
def test_make_trace_rejects_invalid(kwargs):
    base = {"repo": "r", "pillar": "operate", "event": "a.b"}
    base.update(kwargs)
    with pytest.raises(ValueError):
        make_trace(**base)


def test_validate_trace_rejects_missing_and_extra_fields():
    trace = make_trace("r", "govern", "a.b")
    with pytest.raises(ValueError):
        validate_trace({k: v for k, v in trace.items() if k != "payload"})
    with pytest.raises(ValueError):
        validate_trace({**trace, "extra": 1})
    with pytest.raises(ValueError):
        validate_trace("not a dict")


def test_emit_and_read_round_trip(tmp_path):
    path = tmp_path / "nested" / "traces.jsonl"
    first = make_trace("r", "operate", "a.started", payload={"x": 1})
    second = make_trace("r", "operate", "a.done", severity="error")
    emit_trace(path, first)
    emit_trace(path, second)
    assert read_traces(path) == [first, second]
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [first, second]


def test_emit_trace_validates(tmp_path):
    with pytest.raises(ValueError):
        emit_trace(tmp_path / "t.jsonl", {"repo": "r"})


def test_read_traces_missing_file(tmp_path):
    assert read_traces(tmp_path / "nope.jsonl") == []


def test_read_traces_rejects_malformed_line(tmp_path):
    path = tmp_path / "t.jsonl"
    emit_trace(path, make_trace("r", "operate", "a.b"))
    with open(path, "a", encoding="utf-8") as f:
        f.write('{"pillar": "bogus"}\n')
    with pytest.raises(ValueError, match=":2:"):
        read_traces(path)


def test_safe_emit_uses_env_path_and_never_raises(tmp_path, monkeypatch):
    path = tmp_path / "env-traces.jsonl"
    monkeypatch.setenv("LOOP_TRACE_PATH", str(path))
    trace = loop_trace.safe_emit("agent.run.started", {"model": "m"})
    assert trace["repo"] == "ai-travel-card-agent"
    assert trace["pillar"] == "operate"
    assert read_traces(path) == [trace]
    # Unwritable path (a directory) and invalid event are swallowed.
    assert loop_trace.safe_emit("a.b", path=str(tmp_path)) is None
    assert loop_trace.safe_emit("", path=str(path)) is None


def test_trace_path_from_env_default():
    assert loop_trace.trace_path_from_env({}) == "traces.jsonl"
    assert loop_trace.trace_path_from_env(
        {"LOOP_TRACE_PATH": "/tmp/x.jsonl"}) == "/tmp/x.jsonl"
