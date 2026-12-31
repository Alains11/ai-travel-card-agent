# Vendored fallback copy. Delete once loop-core is published and depended on.
"""Registry-driven model selection for the Loop suite.

The model this repo runs can be driven by the suite model registry instead
of the hardcoded default ("gemma4:31b-cloud"):

    LOOP_REGISTRY_URL   base URL of the registry service; the active model
                        is fetched with GET {LOOP_REGISTRY_URL}/api/registry/active
                        (a URL already ending in /api/registry/active is
                        used as-is). Takes precedence over the file.
    LOOP_REGISTRY_FILE  path to a JSON file with the same shapes as the
                        registry response.

Only gate-passed / promoted models are selected. Accepted shapes (the
registry payload is intentionally flexible):

    Single entry:
        {"model": "gemma4:31b-cloud", "status": "promoted"}
        {"model_id": "...", "gate_passed": true}
        {"name": "...", "promoted": true}      ("id" also accepted)
        {"active": { ...entry... }}            ("active_model" / "model"
                                                wrapping an entry, too)
    List of entries (first gate-passed/promoted entry wins):
        {"models": [ ...entries... ]}          ("entries" / "registry" too)
        [ ...entries... ]

    An entry counts as gate-passed/promoted when any of these hold:
        status/state in {"promoted", "gate_passed", "gate-passed",
                         "approved", "active"}
        gate_passed / gatePassed / promoted is true
    List entries must explicitly pass the gate. A single entry with no
    gate fields at all is accepted (the /active endpoint already vouches
    for it); a single entry whose gate fields say it did not pass is not.

Any failure -- no env configured, network error, unreadable/invalid JSON,
no eligible model -- falls back to the current default. Selection never
raises and never blocks for long (5s fetch timeout).
"""
import json
import os
import urllib.request
from pathlib import Path

DEFAULT_MODEL = "gemma4:31b-cloud"

_REGISTRY_PATH = "/api/registry/active"
_PASSING_STATES = {"promoted", "gate_passed", "gate-passed", "approved",
                   "active"}
_NAME_KEYS = ("model", "model_id", "name", "id")
_LIST_KEYS = ("models", "entries", "registry")
_WRAP_KEYS = ("active", "active_model", "model")


def _entry_name(entry):
    if isinstance(entry, str):
        return entry.strip() or None
    if not isinstance(entry, dict):
        return None
    for key in _NAME_KEYS:
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _gate_state(entry):
    """True = passed, False = explicitly not passed, None = no gate info."""
    if not isinstance(entry, dict):
        return None
    seen = False
    for key in ("status", "state"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            seen = True
            if value.strip().lower() in _PASSING_STATES:
                return True
    for key in ("gate_passed", "gatePassed", "promoted"):
        if key in entry:
            seen = True
            if entry[key] is True:
                return True
    return False if seen else None


def _select_from_payload(payload):
    """Pick the eligible model name out of a registry payload, or None."""
    if isinstance(payload, str):
        return payload.strip() or None
    if isinstance(payload, list):
        entries = payload
    elif isinstance(payload, dict):
        entries = None
        for key in _LIST_KEYS:
            if isinstance(payload.get(key), list):
                entries = payload[key]
                break
        if entries is None:
            for key in _WRAP_KEYS:
                if isinstance(payload.get(key), dict):
                    return _select_from_payload(payload[key])
            # Single entry: accept unless its gate fields say it failed.
            if _gate_state(payload) is False:
                return None
            return _entry_name(payload)
    else:
        return None
    for entry in entries:
        if _gate_state(entry) is True:
            name = _entry_name(entry)
            if name:
                return name
    return None


def _fetch_registry_json(url, timeout=5):
    """GET the registry's active-model payload as parsed JSON."""
    url = url.rstrip("/")
    if not url.endswith(_REGISTRY_PATH):
        url += _REGISTRY_PATH
    request = urllib.request.Request(
        url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def select_model_with_source(default=DEFAULT_MODEL, env=None):
    """Return (model_name, source) where source is "registry" or "default"."""
    env = os.environ if env is None else env
    try:
        url = (env.get("LOOP_REGISTRY_URL") or "").strip()
        registry_file = (env.get("LOOP_REGISTRY_FILE") or "").strip()
        if url:
            payload = _fetch_registry_json(url)
        elif registry_file:
            payload = json.loads(
                Path(registry_file).read_text(encoding="utf-8"))
        else:
            return default, "default"
        name = _select_from_payload(payload)
        if name:
            return name, "registry"
    except Exception:
        pass
    return default, "default"


def select_model(default=DEFAULT_MODEL, env=None) -> str:
    """Registry-selected model if eligible, else `default`. Never raises."""
    return select_model_with_source(default=default, env=env)[0]


def resolve_model(explicit=None, default=DEFAULT_MODEL, env=None):
    """Return (model_name, source): explicit (e.g. CLI --model) wins, then
    the registry, then the default. Source is "explicit"/"registry"/"default".
    """
    if explicit:
        return explicit, "explicit"
    return select_model_with_source(default=default, env=env)
