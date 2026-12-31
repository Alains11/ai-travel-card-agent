"""Loop-core shim: canonical code in loop_core.traces; vendored fallback default.

Until loop-core is published and added as a dependency, _vendored_loop_trace.py
keeps this repo self-contained/offline. LOOP_USE_CORE=1 (loop-core installed)
switches canonical names to the shared implementation; repo-specific
names/defaults remain vendored.
"""

import os as _os

from _vendored_loop_trace import (  # noqa: F401
    DEFAULT_TRACE_PATH,
    PILLAR,
    PILLARS,
    REPO,
    SEVERITIES,
    TRACE_FIELDS,
    emit_trace,
    make_trace,
    read_traces,
    safe_emit,
    trace_path_from_env,
    validate_trace,
)

__all__ = [
    "DEFAULT_TRACE_PATH",
    "PILLAR",
    "PILLARS",
    "REPO",
    "SEVERITIES",
    "TRACE_FIELDS",
    "emit_trace",
    "make_trace",
    "read_traces",
    "safe_emit",
    "trace_path_from_env",
    "validate_trace",
    "USING_LOOP_CORE",
]

USING_LOOP_CORE = False
if _os.environ.get("LOOP_USE_CORE") == "1":
    try:
        from loop_core.traces import (  # noqa: F401
            PILLARS,
            SEVERITIES,
            TRACE_FIELDS,
            emit_trace,
            make_trace,
            read_traces,
            validate_trace,
        )

        USING_LOOP_CORE = True
    except ImportError:
        pass
