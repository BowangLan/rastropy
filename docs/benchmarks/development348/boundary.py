"""Exercise the direct Table.loc match limit in fresh processes, outside timing."""

import gc
import json
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.table import Table

import rastropy as rt
from docs.benchmarks.development348.measure import bindings, digest, index_state, require

LIMIT = 4_000_000


def exercise(n, direct):
    # Ten thousand targets with 400 visits each. The final target may
    # have one extra visit. This tests size and repeat expansion only.
    packed = np.empty(n, dtype=[("target", "<i4"), ("visit", ">i4")])
    packed["visit"] = np.arange(n, dtype="<i4")
    packed["target"] = np.minimum(np.arange(n, dtype="<i4") // 400, 9999)
    t = Table(packed, copy=False)
    t.add_index("target")
    source = index_state(t, "target")
    req = np.random.default_rng(348).permutation(10_000).astype("<i4")
    initial = bindings()
    with (
        warnings.catch_warnings(record=True) as caught,
        rt.capture_dispatch() as calls,
        rt.accelerate_index_lookup() if direct else nullcontext(),
        rt.accelerate_indexed_slicing() if direct else nullcontext() as owner,
    ):
        warnings.simplefilter("always")
        selected = t.loc[req]
    gc.collect()
    require(bindings() == initial and not caught, "methods or warning")
    require(source == index_state(t, "target"), "source")
    require(len(selected) == n and selected.primary_key == ("target",), "result shape")
    require(all(not np.shares_memory(selected[k], t[k]) for k in t.colnames), "alias")
    expected = (req[:, None] * 400 + np.arange(400, dtype="<i4")).ravel()
    if n == LIMIT + 1:
        stop = (int(np.flatnonzero(req == 9999)[0]) + 1) * 400
        expected = np.insert(expected, stop, LIMIT)
    require(np.array_equal(selected["visit"], expected), "visit order")
    require(np.array_equal(selected["target"], packed["target"][expected]), "targets")
    labels = selected.indices["target"].index.data.row_index
    require(np.array_equal(expected[np.asarray(labels)], np.arange(n, dtype="<i4")), "permutation")
    events = {"|".join(k): v for k, v in calls.items()}
    allowed = direct and n == LIMIT
    require(events.get("table.index_lookup.rows|rust|array", 0) == int(allowed), "direct")
    require(events.get("table.gather.records|rust|packed", 0) == int(allowed), "packed")
    require(events.get("table.index_lookup|rust|1", 0) == int(allowed), "lookup")
    if direct:
        require(owner.installed and owner.restored and not owner.issues, "scope")
    return dict(
        rows=n,
        source=source,
        result=index_state(selected, "target"),
        order=digest(expected),
        events=events,
        counters=dict(owner.counts) if direct else {},
    )


if __name__ == "__main__":
    n = int(sys.argv[1])
    require(n in (LIMIT, LIMIT + 1) and sys.argv[2] in ("stock", "direct"), "case")
    doc = exercise(n, sys.argv[2] == "direct")
    Path(sys.argv[3]).write_text(json.dumps(doc, indent=2) + "\n")
