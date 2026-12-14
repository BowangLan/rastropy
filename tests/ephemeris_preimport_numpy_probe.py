# ruff: noqa: E402
"""Fresh-process negative admission fixture; no frozen profile is imported."""

import json
import sys

import erfa
import numpy as np

name = sys.argv[1]
a = np.full(256, 2457545.0)
b = np.linspace(-0.49, 0.49, 256)
canonical = erfa.core.epv00
module = erfa.core.ufunc if name == "raw" else np
attribute = "epv00" if name == "raw" else name
original = getattr(module, attribute)
calls = []


def replacement(*args, **kwargs):
    calls.append(1)
    return original(*args, **kwargs)


setattr(module, attribute, replacement)
import rastropy._ephemeris as c

assert c._HELPERS_OK is False
calls.clear()
expected = canonical(a, b)
reference_calls = len(calls)
calls.clear()
with c._EphemerisReuse() as scope:
    outputs = [erfa.epv00(a, b), erfa.epv00(a, b)]
    assert not scope.counts and scope.fallbacks["global_policy_or_binding"] == 2
    assert scope.cache.stats()["hits"] == scope.cache.stats()["misses"] == 0
for output in outputs:
    for x, y in zip(output, expected):
        assert (
            x.dtype is y.dtype and x.tobytes() == y.tobytes() and x.base is None and x.flags.owndata
        )
assert len(calls) == 2 * reference_calls
print(
    json.dumps(
        {
            "helper": name,
            "admission_rejected": True,
            "original_calls_preserved": True,
            "native_probes": 0,
        }
    )
)
