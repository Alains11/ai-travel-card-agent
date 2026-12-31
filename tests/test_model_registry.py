"""Tests for registry-driven model selection (model_registry.py)."""
import json
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import model_registry
from model_registry import DEFAULT_MODEL, resolve_model, select_model


def _write(tmp_path, payload):
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return {"LOOP_REGISTRY_FILE": str(path)}


def test_no_registry_configured_falls_back_to_default():
    assert select_model(env={}) == DEFAULT_MODEL
    assert model_registry.select_model_with_source(env={}) == (
        DEFAULT_MODEL, "default")


@pytest.mark.parametrize("payload,expected", [
    ({"model": "m1", "status": "promoted"}, "m1"),
    ({"model_id": "m2", "gate_passed": True}, "m2"),
    ({"name": "m3", "promoted": True}, "m3"),
    ({"id": "m4", "state": "gate-passed"}, "m4"),
    ({"active": {"model": "m5", "status": "promoted"}}, "m5"),
    ({"active_model": {"model": "m6"}}, "m6"),
    ({"model": {"name": "m7", "gatePassed": True}}, "m7"),
    ({"model": "m8"}, "m8"),  # single active entry, no gate info
    ({"models": [{"model": "skip", "status": "candidate"},
                 {"model": "m9", "status": "promoted"}]}, "m9"),
    ({"entries": [{"model": "m10", "gate_passed": True}]}, "m10"),
    ([{"model": "skip"},  # list entries must explicitly pass the gate
      {"model": "m11", "status": "approved"}], "m11"),
])
def test_file_shapes_select_gate_passed_model(tmp_path, payload, expected):
    assert select_model(env=_write(tmp_path, payload)) == expected


@pytest.mark.parametrize("payload", [
    {"model": "m", "status": "candidate"},
    {"model": "m", "gate_passed": False},
    {"models": [{"model": "m", "status": "rejected"}]},
    {"models": []},
    {"unrelated": True},
    {"model": "   ", "status": "promoted"},
    "  ",
    42,
])
def test_ineligible_payloads_fall_back(tmp_path, payload):
    assert select_model(env=_write(tmp_path, payload)) == DEFAULT_MODEL


def test_missing_and_invalid_file_fall_back(tmp_path):
    assert select_model(
        env={"LOOP_REGISTRY_FILE": str(tmp_path / "nope.json")}) == DEFAULT_MODEL
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert select_model(env={"LOOP_REGISTRY_FILE": str(bad)}) == DEFAULT_MODEL


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_url_fetches_active_endpoint(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout=None):
        seen["url"] = request.full_url
        return _FakeResponse({"model": "remote-model", "status": "promoted"})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    env = {"LOOP_REGISTRY_URL": "https://registry.example.com/"}
    assert select_model(env=env) == "remote-model"
    assert seen["url"] == "https://registry.example.com/api/registry/active"


def test_url_already_pointing_at_active_endpoint(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout=None):
        seen["url"] = request.full_url
        return _FakeResponse({"model": "remote-model", "status": "promoted"})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    env = {"LOOP_REGISTRY_URL":
           "https://registry.example.com/api/registry/active"}
    assert select_model(env=env) == "remote-model"
    assert seen["url"] == "https://registry.example.com/api/registry/active"


def test_url_failure_falls_back_and_url_beats_file(tmp_path, monkeypatch):
    def boom(request, timeout=None):
        raise OSError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    env = {"LOOP_REGISTRY_URL": "https://registry.example.com",
           **_write(tmp_path, {"model": "file-model", "status": "promoted"})}
    # URL is authoritative when set; its failure falls back to the default.
    assert select_model(env=env) == DEFAULT_MODEL


def test_resolve_model_explicit_wins(tmp_path):
    env = _write(tmp_path, {"model": "registry-model", "status": "promoted"})
    assert resolve_model("cli-model", env=env) == ("cli-model", "explicit")
    assert resolve_model(None, env=env) == ("registry-model", "registry")
    assert resolve_model(None, env={}) == (DEFAULT_MODEL, "default")
