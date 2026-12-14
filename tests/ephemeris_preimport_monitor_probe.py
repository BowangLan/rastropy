# ruff: noqa: E402
"""Fresh-process query-admission negatives, never a workflow replay."""

import json
import sys

import erfa
import numpy as np

name = sys.argv[1]
original = erfa.core.epv00
calls = []
monitor = sys.monitoring
if name == "namespace_fake":
    sys.monitoring = object()  # wrong namespace, no fake module/sys.modules injection
elif name == "namespace_missing":
    sys.monitoring = None
else:
    owner = (
        sys if name in ("getprofile", "gettrace", "getprofile_alias", "gettrace_alias") else monitor
    )
    attribute = name.replace("_alias", "")
    reference = getattr(owner, attribute)
    if name.endswith("_alias"):
        alias = (
            "gettrace"
            if attribute == "getprofile"
            else "getprofile"
            if attribute == "gettrace"
            else "get_events"
            if attribute != "get_events"
            else "get_tool"
        )
        replacement = getattr(owner, alias)
    else:

        def replacement(*args, **kwargs):
            calls.append(1)
            return reference(*args, **kwargs)

    setattr(owner, attribute, replacement)
import rastropy._ephemeris as c

if c._MONITOR_CAPI_OK or c._HELPERS_OK:
    raise RuntimeError("mutated C query admitted")
a = np.full(256, 2457545.0)
b = np.linspace(-0.49, 0.49, 256)
expected = original(a, b)
with c._EphemerisReuse(backend="rust") as scope:
    outputs = [erfa.epv00(a, b), erfa.epv00(a, b)]
    if scope.counts or scope.cache.stats()["hits"] or scope.cache.stats()["misses"]:
        raise RuntimeError("private cache probe occurred")
    if scope.fallbacks["global_policy_or_binding"] != 2:
        raise RuntimeError("missing original fallback")
if calls:
    raise RuntimeError("untrusted Python query was called")
if erfa.epv00 is not original:
    raise RuntimeError("original binding not restored")
if any(
    x.dtype is not y.dtype or x.shape != y.shape or x.tobytes() != y.tobytes()
    for result in outputs
    for x, y in zip(result, expected)
):
    raise RuntimeError("fallback outputs differ")
print(
    json.dumps(
        {
            "case": name,
            "capi_admission_rejected": True,
            "untrusted_query_calls": len(calls),
            "cache_probes": 0,
            "original_binding_restored": True,
        }
    )
)
