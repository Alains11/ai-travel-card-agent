# Vendored fallback copy. Delete once loop-core is published and depended on.
"""Loop trace contract: JSONL trace events shared across the suite repos.

Every trace event is a JSON object with exactly these fields:

    trace_id   str, uuid4 hex by default
    repo       str, non-empty (this repo: "ai-travel-card-agent")
    pillar     "operate" | "verify" | "govern" (this repo: "operate")
    event      str, non-empty, dotted (e.g. "agent.run.started")
    severity   "debug" | "info" | "warning" | "error" | "critical"
               (default "info")
    payload    dict (default {})
    timestamp  ISO-8601 UTC string, e.g. "2026-12-31T04:00:00Z"

Events are appended one per line (JSONL) to a trace file. The path comes
from the LOOP_TRACE_PATH environment variable, defaulting to "traces.jsonl".
"""
import json
import os
import uuid
from datetime import datetime, timezone, UTC
from pathlib import Path

REPO = "ai-travel-card-agent"
PILLAR = "operate"

PILLARS = ("operate", "verify", "govern")
SEVERITIES = ("debug", "info", "warning", "error", "critical")
TRACE_FIELDS = ("trace_id", "repo", "pillar", "event", "severity",
                "payload", "timestamp")

DEFAULT_TRACE_PATH = "traces.jsonl"


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_trace(obj) -> dict:
    """Validate a trace object against the contract. Returns it unchanged.

    Raises ValueError on any violation: not a dict, missing/extra fields,
    empty repo/event/trace_id, invalid pillar/severity, non-dict payload,
    or an unparseable timestamp.
    """
    if not isinstance(obj, dict):
        raise ValueError(f"trace must be a dict, got {type(obj).__name__}")
    keys = set(obj)
    expected = set(TRACE_FIELDS)
    if keys != expected:
        missing = sorted(expected - keys)
        extra = sorted(keys - expected)
        raise ValueError(
            f"trace fields must be exactly {list(TRACE_FIELDS)}; "
            f"missing={missing}, extra={extra}")
    if not isinstance(obj["trace_id"], str) or not obj["trace_id"].strip():
        raise ValueError("trace_id must be a non-empty string")
    if not isinstance(obj["repo"], str) or not obj["repo"].strip():
        raise ValueError("repo must be a non-empty string")
    if obj["pillar"] not in PILLARS:
        raise ValueError(f"pillar must be one of {PILLARS}, got {obj['pillar']!r}")
    if not isinstance(obj["event"], str) or not obj["event"].strip():
        raise ValueError("event must be a non-empty string")
    if obj["severity"] not in SEVERITIES:
        raise ValueError(
            f"severity must be one of {SEVERITIES}, got {obj['severity']!r}")
    if not isinstance(obj["payload"], dict):
        raise ValueError("payload must be a dict")
    ts = obj["timestamp"]
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    try:
        datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"timestamp is not ISO-8601: {ts!r}") from None
    return obj


def make_trace(repo, pillar, event, severity="info", payload=None,
               trace_id=None, timestamp=None) -> dict:
    """Build (and validate) a trace event dict."""
    trace = {
        "trace_id": trace_id if trace_id is not None else uuid.uuid4().hex,
        "repo": repo,
        "pillar": pillar,
        "event": event,
        "severity": severity,
        "payload": dict(payload) if payload is not None else {},
        "timestamp": timestamp if timestamp is not None else _utc_now_iso(),
    }
    return validate_trace(trace)


def emit_trace(path, trace) -> dict:
    """Validate and append a trace event as one JSONL line. Returns it."""
    validate_trace(trace)
    path = Path(path)
    if path.parent and str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(trace) + "\n")
    return trace


def read_traces(path) -> list:
    """Read and validate all trace events from a JSONL file.

    Returns [] if the file does not exist. Raises ValueError (with the
    line number) on a malformed line.
    """
    path = Path(path)
    if not path.exists():
        return []
    traces = []
    for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}:{lineno}: invalid JSON: {e}") from None
        try:
            traces.append(validate_trace(obj))
        except ValueError as e:
            raise ValueError(f"{path}:{lineno}: {e}") from None
    return traces


def trace_path_from_env(env=None) -> str:
    """Trace file path: LOOP_TRACE_PATH, else "traces.jsonl"."""
    env = os.environ if env is None else env
    return env.get("LOOP_TRACE_PATH") or DEFAULT_TRACE_PATH


def safe_emit(event, payload=None, severity="info", path=None,
              repo=REPO, pillar=PILLAR):
    """Emit a trace for this repo, swallowing every failure.

    Tracing must never break the main flow, so any error (bad path,
    unwritable file, invalid event) returns None instead of raising.
    Returns the emitted trace on success.
    """
    try:
        trace = make_trace(repo, pillar, event, severity=severity,
                           payload=payload)
        return emit_trace(path if path is not None else trace_path_from_env(),
                          trace)
    except Exception:
        return None
