"""Tests that main.run_agent emits Loop traces and selects its model via
the registry, without tracing ever breaking the run.

Heavy third-party imports are stubbed, as in test_card_helpers.py.
"""
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ollama = sys.modules.setdefault("ollama", types.ModuleType("ollama"))
flight_search = types.ModuleType("flight_search")
flight_search.search_flights = lambda o, d, date: {"price": 500,
                                                   "currency": "USD"}
sys.modules.setdefault("flight_search", flight_search)

import main
from loop_trace import read_traces

CARDS = [{"card_name": "Chase Sapphire Preferred", "welcome_bonus": "60k",
          "annual_fee": "$95"},
         {"card_name": "Amex Business Gold", "welcome_bonus": "70k",
          "annual_fee": "$375"}]


def _setup(tmp_path, monkeypatch, chat=None):
    cards_file = tmp_path / "cards.json"
    cards_file.write_text(json.dumps(CARDS), encoding="utf-8")
    monkeypatch.setattr(main, "CARDS_FILE", cards_file)
    monkeypatch.setattr(main, "SEED_FILE", tmp_path / "card.json")
    monkeypatch.setattr(
        main, "search_flights",
        lambda o, d, date: {"price": 500, "currency": "USD"})
    monkeypatch.setattr(
        ollama, "chat",
        chat or (lambda model, messages: {"message": {"content": "Top: X"}}),
        raising=False)
    trace_path = tmp_path / "traces.jsonl"
    monkeypatch.setenv("LOOP_TRACE_PATH", str(trace_path))
    monkeypatch.delenv("LOOP_REGISTRY_URL", raising=False)
    monkeypatch.delenv("LOOP_REGISTRY_FILE", raising=False)
    return trace_path


def test_run_agent_emits_action_traces(tmp_path, monkeypatch):
    trace_path = _setup(tmp_path, monkeypatch)
    result = main.run_agent(debug=False)
    assert "Top: X" in result

    traces = read_traces(trace_path)
    assert [t["event"] for t in traces] == [
        "agent.run.started",
        "agent.flight_search.completed",
        "agent.cards.loaded",
        "agent.analysis.completed",
        "agent.run.completed",
    ]
    assert all(t["repo"] == "ai-travel-card-agent" for t in traces)
    assert all(t["pillar"] == "operate" for t in traces)
    started = traces[0]["payload"]
    assert started["model"] == "gemma4:31b-cloud"
    assert started["model_source"] == "default"
    assert traces[1]["payload"]["price"] == 500
    assert traces[2]["payload"]["cards"] == 1
    assert traces[2]["payload"]["excluded_business"] == 1
    assert traces[-1]["payload"]["outcome"] == "ok"


def test_run_agent_uses_registry_model(tmp_path, monkeypatch):
    trace_path = _setup(tmp_path, monkeypatch)
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps(
        {"model": "registry-model", "status": "promoted"}), encoding="utf-8")
    monkeypatch.setenv("LOOP_REGISTRY_FILE", str(registry))

    seen = {}

    def chat(model, messages):
        seen["model"] = model
        return {"message": {"content": "ok"}}

    monkeypatch.setattr(ollama, "chat", chat, raising=False)
    main.run_agent(debug=False)
    assert seen["model"] == "registry-model"
    started = read_traces(trace_path)[0]
    assert started["payload"]["model_source"] == "registry"

    # An explicit model (CLI --model) beats the registry.
    main.run_agent(model_name="cli-model", debug=False)
    assert seen["model"] == "cli-model"


def test_run_agent_ollama_failure_traced(tmp_path, monkeypatch):
    def chat(model, messages):
        raise RuntimeError("ollama down")

    trace_path = _setup(tmp_path, monkeypatch, chat=chat)
    result = main.run_agent(debug=False)
    assert result.startswith("Error calling Ollama")
    traces = read_traces(trace_path)
    assert [t["event"] for t in traces][-2:] == [
        "agent.analysis.failed", "agent.run.completed"]
    assert traces[-2]["severity"] == "error"
    assert traces[-1]["payload"]["outcome"] == "ollama_error"


def test_tracing_failure_never_breaks_run(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("LOOP_TRACE_PATH", str(tmp_path))  # a directory
    result = main.run_agent(debug=False)
    assert "Top: X" in result
