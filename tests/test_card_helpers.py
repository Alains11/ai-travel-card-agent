"""Unit tests for pure helpers in updater.py / trip_planner.py.

Heavy third-party imports (ollama, trafilatura, ddgs, schedule) are stubbed
so the tests run anywhere without network or API keys.

Run: python -m pytest tests/ -q
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

for name in ["ollama", "trafilatura", "schedule"]:
    sys.modules.setdefault(name, types.ModuleType(name))
ddgs = types.ModuleType("ddgs")
ddgs.DDGS = object
exc = types.ModuleType("ddgs.exceptions")
class _E(Exception):
    pass
exc.DDGSException = _E
exc.RatelimitException = _E
ddgs.exceptions = exc
sys.modules.setdefault("ddgs", ddgs)
sys.modules.setdefault("ddgs.exceptions", exc)

import trip_planner
import updater


def test_strip_json_fences_plain():
    assert updater._strip_json_fences('{"a": 1}') == '{"a": 1}'


def test_strip_json_fences_fenced():
    assert updater._strip_json_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert trip_planner._strip_json_fences('```\n{"b": 2}\n```') == '{"b": 2}'


def test_is_business_card():
    assert trip_planner._is_business_card("Chase Ink Business Preferred")
    assert trip_planner._is_business_card("Amex Corporate Card")
    assert not trip_planner._is_business_card("Chase Sapphire Preferred")


def test_data_is_stale_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "CARDS_FILE", tmp_path / "cards.json")
    assert updater._data_is_stale() is True


def test_data_is_stale_when_timestamp_missing(tmp_path, monkeypatch):
    cards = tmp_path / "cards.json"
    cards.write_text('{"cards": []}', encoding="utf-8")
    monkeypatch.setattr(updater, "CARDS_FILE", cards)
    assert updater._data_is_stale() is True


def test_trip_legs_configured():
    assert trip_planner.LEGS
    assert all("label" in leg and "query" in leg for leg in trip_planner.LEGS)
