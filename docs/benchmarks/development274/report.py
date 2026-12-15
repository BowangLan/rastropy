"""Verify the four-arm ZTF archive and recompute paired elapsed-time comparisons."""

import argparse
import json
from pathlib import Path

import numpy as np

from benchmarks import quality_catalog as q

HERE = Path(__file__).resolve().parent
JOBS = HERE / "jobs"
PLAN = "c6880e50b4807c9563ff774d036da52b73a6be8c32c906e1b618032c7eb47bdb"
SUMS = "634edf5ce4421bbf0997f01567993914f32194744ef8c9e8e5433bc5c199c252"
CLOCKS = ("setup_ns", "read_ns", "group_ns", "callbacks_ns", "select_ns")
PAIRS = {"A/B": (0, 1), "A/C": (0, 2), "A/D": (0, 3), "C/D": (2, 3)}


def require(ok, name):
    if not ok:
        raise ValueError(name)


def verify_plan(folder):
    path = folder / "plan.json"
    plan = json.loads(path.read_bytes())
    tiers = plan["tiers"]
    require(tiers and len(set(tiers)) == len(tiers) and set(tiers) <= q.TIERS.keys(), "tiers")
    require(plan["seed"] == q.SEED and plan["rounds"] == q.ROUNDS, "design")
    require(plan["tile"] == q.original.PINNED_REFERENCE["sha256"], "tile")
    require(plan["driver"] == q.original.digest(q.__file__), "driver")
    require(plan["pipeline"] == q.original.digest(q.original.__file__), "pipeline")
    require(set(plan["python_sources"]) == set(q.PYTHON_FILES), "source list")
    if folder == JOBS:
        require(tiers == list(q.TIERS) and q.original.digest(path) == PLAN, "archived plan")
        sums = folder / "SHA256SUMS"
        require(q.original.digest(sums) == SUMS, "archive membership")
        names = ["plan.json", *(t + ".jsonl" for t in tiers)]
        expected = "".join(f"{q.original.digest(folder / name)}  {name}\n" for name in names)
        require(sums.read_text() == expected, "raw observations")
    return plan


def ratios(matrix):
    x = np.asarray(matrix, dtype=np.float64)
    require(x.shape == (4, q.ROUNDS) and np.all(np.isfinite(x) & (x > 0)), "elapsed samples")
    idx = np.random.default_rng(q.SEED).integers(0, q.ROUNDS, (10_000, q.ROUNDS))
    point = np.median(x, axis=1)
    boot = np.median(x[:, idx], axis=2)
    result = {}
    for label, (i, j) in PAIRS.items():
        low, high = np.percentile(boot[i] / boot[j], [2.5, 97.5])
        result[label] = [float(low), float(point[i] / point[j]), float(high)]
    return result


def decision(r, key):
    a, _, b = r["A/B"]
    lo, mid, _ = r[key]
    if a < 0.95 or b > 1.05:
        return "inconclusive"
    if lo >= 100 and mid > 1.05:
        return "100×"
    if lo > 1 and mid > 1.05:
        return "gain"
    return "gain unconfirmed"


def summarize(rows, plan, tier):
    reference = q.oracle(tier)
    require(len(rows) == 4 * (q.ROUNDS + 1), "trial count")
    by_arm = {k: [] for k in q.ARMS}
    for row, (index, arm) in zip(rows, q.schedule(tier), strict=True):
        q.validate(row, reference, tier, index, arm, plan)
        if index:
            by_arm[arm].append(row)

    def values(k):
        return np.array([[r[k] for r in group] for group in by_arm.values()], dtype=np.float64)

    elapsed = values("elapsed_ns")
    estimates = ratios(elapsed)
    measures = {"elapsed": np.median(elapsed, axis=1) / 1e9}
    for field in CLOCKS:
        measures[field[:-3]] = np.median(values(field), axis=1) / 1e9
    measures["cpu"] = np.median(values("cpu_ns"), axis=1) / 1e9
    measures["mib"] = np.max(values("rss_kib"), axis=1) / 1024
    return {
        "counts": {k: reference[k] for k in ("raw", "visits", "masked", "sources", "selected")},
        "times": {k: x.tolist() for k, x in measures.items()},
        "ratios": estimates,
        "decisions": {k: decision(estimates, k) for k in ("A/C", "A/D", "C/D")},
    }


def load(folder=JOBS):
    plan = verify_plan(folder)
    results = {}
    for tier in plan["tiers"]:
        lines = (folder / (tier + ".jsonl")).read_bytes().splitlines()
        results[tier] = summarize([json.loads(x) for x in lines], plan, tier)
    return plan, results


def ratio(row, digits=2):
    a, b, c = row
    return f"{b:.{digits}f} [{a:.{digits}f}, {c:.{digits}f}]"


def report(plan, data):
    yield "# Matched ZTF catalog runs\n"
    yield f"Source `{plan['source']}` on logical CPU {plan['cpu']}."
    versions = zip(("Python", "Astropy", "NumPy", "PyArrow"), plan["versions"], strict=True)
    yield ", ".join(f"{k} {v}" for k, v in versions) + ".\n"
    yield "All programs agreed with the earlier stock digests for every trial."
    yield "No worker reported a warning. Each scoped worker used Rust grouping"
    yield "and three Rust aggregates. Only D used Rust Parquet decoding.\n"
    yield "| Size | Objects read | Visits read | Retained | Masked | Groups | Selected |"
    yield "|---|---:|---:|---:|---:|---:|---:|"
    for t, d in data.items():
        numbers = [q.TIERS[t], *d["counts"].values()]
        yield f"| {t} | " + " | ".join(f"{x:,}" for x in numbers) + " |"
    yield "\n## File through selection\n"
    yield "Times are elapsed seconds, using medians over the 12 scored rounds."
    yield "A and B use stock Astropy. C uses scoped Astropy with the same projected"
    yield "PyArrow read. D uses the Rust reader extension and the same scoped calls."
    yield "Each interval is a paired bootstrap estimate at 95%. See the [method](METHOD.md).\n"
    yield "| Size | A (s) | B (s) | C (s) | D (s) | A/B control |"
    yield "|---|---:|---:|---:|---:|---:|"
    for t, d in data.items():
        items = [*(f"{v:.5f}" for v in d["times"]["elapsed"]), ratio(d["ratios"]["A/B"], 4)]
        yield f"| {t} | " + " | ".join(items) + " |"
    yield "\nThe primary comparison is A/C. A/D changes the loader. C/D compares the"
    yield "two accelerated programs. Decisions use unrounded values and require the"
    yield "whole control interval to remain within [0.95, 1.05].\n"
    yield "| Size | A/C | Decision | A/D | Decision | C/D | Decision |"
    yield "|---|---:|---|---:|---|---:|---|"
    for t, d in data.items():
        cells = []
        for key, result in d["decisions"].items():
            cells.extend([ratio(d["ratios"][key]), result])
        yield f"| {t} | " + " | ".join(cells) + " |"
    yield "\n## Diagnostics\n"
    yield "Each stage and total CPU time use their own median in seconds. The sum"
    yield "of the stage medians can differ from the median elapsed time. RSS is the"
    yield "maximum measured worker peak in MiB including interpreter imports."
    yield "Round zero is excluded throughout.\n"
    yield "| Size | Arm | Enter | Load | Group | Callbacks | Select and exit | CPU | RSS |"
    yield "|---|---|---:|---:|---:|---:|---:|---:|---:|"
    for t, d in data.items():
        for i, arm in enumerate("ABCD"):
            metrics = list(d["times"].values())[1:]
            yield f"| {t} | {arm} | " + " | ".join(f"{v[i]:.6f}" for v in metrics) + " |"


def chart_data(data):
    def pretty(x):
        if isinstance(x, dict):
            return {k: pretty(v) for k, v in x.items()}
        if isinstance(x, list):
            return [pretty(v) for v in x]
        return round(x, 8) if type(x) is float else x

    return json.dumps(pretty(data), separators=(",", ":"))


def chart(data, refresh):
    file = HERE / "results.html"
    marker = '<script id="records" type="application/json">'
    start, rest = file.read_text().split(marker)
    block, tail = rest.split("</script>", maxsplit=1)
    payload = chart_data(data)
    if refresh:
        file.write_text(start + marker + payload + "</script>" + tail)
    else:
        require(block == payload, "chart drift")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, default=JOBS)
    parser.add_argument("--refresh-chart", action="store_true")
    options = parser.parse_args()
    directory = options.jobs.resolve()
    plan, results = load(directory)
    if directory == JOBS:
        chart(results, options.refresh_chart)
    elif options.refresh_chart:
        parser.error("Only the archive can populate the public chart")
    print("\n".join(report(plan, results)))
