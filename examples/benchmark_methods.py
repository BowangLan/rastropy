"""Generate local comparison charts from the offline README examples."""

import argparse
import json
import platform
import random
from contextlib import nullcontext
from itertools import permutations
from pathlib import Path
from time import perf_counter_ns

import astropy
import numpy as np

from examples.compare_methods import cases, check, warmup
from rastropy import _native
from scripts.benchmark_charts import METHOD_SCOPES, METHODS, chart, summarize
from scripts.position_charts import CALL, SCOPE

SEED = 3172026
ARMS = ("stock", "scoped", "repeat")
# Use more repetitions for sub-millisecond calls. Both backends get the same count.
REPS = {
    "corners": 8,
    "flux": 8,
    "julian_dates": 1,
    "jackknife": 2,
    "ordered_series": 12,
    "shuffled_series": 12,
    "positions": 1,
    "latitude_cut": 1,
    "rotate": 1,
    "packed_norm": 1,
    "polar": 1,
    "reconstruct": 1,
    "minimum": 1,
    "maximum": 1,
    "scatter": 1,
    "nearby_names": 3,
    "shuffled_names": 1,
    "catalog_names": 1,
    "native_ids": 1,
    "fits_ids": 1,
    "read_table": 1,
    "read_missing": 1,
    "write_table": 1,
}


def schedule():
    rng = random.Random(SEED)
    for _ in range(4):
        orders = list(permutations(ARMS))
        rng.shuffle(orders)
        yield from orders


def visit(example, reference, arm):
    # Include entry and restoration. Assess the result outside the clock.
    start = perf_counter_ns()
    with example.context() if arm == "scoped" else nullcontext():
        result = example.operation()
    elapsed = perf_counter_ns() - start
    check(example, result, reference)
    return elapsed


def measure(example):
    reference, calls = warmup(example)
    name = example.operation.__name__
    samples = []
    for order in schedule():
        samples.append(
            {arm: [visit(example, reference, arm) for _ in range(REPS[name])] for arm in order}
        )
    return {
        "case": name,
        "scope": example.scope.__name__,
        "options": example.options or {},
        "input": example.detail,
        "warmup_calls": {"|".join(key): n for key, n in calls.items()},
        "rounds_ns": samples,
    }


def comparison(record):
    samples = record["rounds_ns"]
    if [tuple(row) for row in samples] != list(schedule()):
        raise ValueError("Incomplete or reordered comparison")
    times = np.array([[s[arm] for s in samples] for arm in ARMS])
    if times.shape != (3, len(samples), REPS[record["case"]]) or np.any(times <= 0):
        raise ValueError("Expected complete batches of positive elapsed times")
    m = summarize(*times.mean(axis=2), SEED)
    m["scope"] = record["scope"]
    if record.get("options"):
        args = ", ".join(f"{key}={value!r}" for key, value in record["options"].items())
        m["scope_label"] = f"{m['scope']}({args})"
    native = any(key.split("|")[1] == "rust" for key in record["warmup_calls"])
    if not m["stable"]:
        m["note"] = "Noisy repeat"
        m["ratio"] = None
    elif m["high"] < 1:
        m["note"] = "Slower"
    m["native"] = native
    return m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("benchmark-results/methods"))
    out = parser.parse_args().out
    records, rows = [], []
    print("Synthetic inputs · milliseconds per call · 24 rounds")
    print(f"{'Example':20} {'Astropy':>10} {'Rastropy':>10} {'Speedup':>9}   Warm-up")
    labels = [(label, METHOD_SCOPES[study, key][0]) for label, _, study, key in METHODS]
    labels.append((CALL, SCOPE))
    labels.append(("SkyCoord · Galactic cut", SCOPE))
    labels.extend(
        (call, "accelerate_geometry")
        for call in (
            "points.transform(matrix)",
            "rotated.norm()",
            "S.from_cartesian(rotated)",
            "sky.to_cartesian()",
        )
    )
    labels.extend(
        (f"groups.aggregate(np.{op})", "accelerate_tables") for op in ("nanmin", "nanmax", "nanstd")
    )
    labels.extend([('names.argsort(kind="stable")', "accelerate_column_sort")] * 2)
    labels.extend((f"table.loc[{key}]", "catalog_selection") for key in ("names", "ids", "ids"))
    labels.extend(
        (call, "accelerate_fits_tables")
        for call in ("Table.read(stream)", "Table.read(stream)", "table.write(stream)")
    )
    for example, (name, scope) in zip(cases(), labels, strict=True):
        record = measure(example)
        if record["scope"] != scope:
            raise ValueError(f"Scope mismatch for {name}")
        m = comparison(record)
        record["method"] = name
        record["summary_ms"] = m
        records.append(record)
        detail = example.detail if m["native"] else example.detail + " · no Rust"
        rows.append((name, detail, m))
        speed = "—" if m["ratio"] is None else f"{m['ratio']:.2f}×"
        routes = [k.split("|")[0] for k in record["warmup_calls"] if "|rust|" in k]
        print(
            f"{record['case']:20} {m['stock']:10.3f} {m['scoped']:10.3f} {speed:>9}   "
            f"{', '.join(routes) or 'No Rust'}"
        )
    out.mkdir(parents=True, exist_ok=True)
    raw = {
        "python": platform.python_version(),
        "astropy": astropy.__version__,
        "numpy": np.__version__,
        "build": _native.build_info(),
        "seed": SEED,
        "cases": records,
    }
    (out / "methods.json").write_text(json.dumps(raw, indent=2, allow_nan=False) + "\n")
    for mobile in (False, True):
        path = out / ("methods-mobile.svg" if mobile else "methods.svg")
        path.write_text(chart("Local · synthetic inputs", rows, mobile))
    print(f"Saved SVG charts and raw rounds in {out}. A dash means the stock repeat was noisy.")


if __name__ == "__main__":
    main()
