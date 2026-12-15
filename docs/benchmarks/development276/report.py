"""Recompute paired Fermi copy comparisons from all twelve worker files."""

import argparse
import json
import re
from pathlib import Path

import numpy as np
from fermi import ARMS, KINDS, ORDER, SIZES, SOURCE

from docs.benchmarks.development275 import schedule
from docs.benchmarks.development275.schedule import ENV, SEED, require, sha

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "measurements"
LABELS = dict(events="Original events", list="List", tuple="Tuple", array="NumPy array")


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value)


def positive(value):
    return type(value) is int and value > 0


def validate(data, size, kind):
    n = SIZES[size]
    require((data["size"], data["kind"], data["n"]) == (size, kind, n), "case")
    require(data["file"] == SOURCE and data["worker"] == sha(HERE / "fermi.py"), "source")
    require(data["rows"] == (n if kind == "events" else 128), "rows")
    require(digest(data["binary"]) and positive(data["peak_kib"]), "build or memory")
    require(data["versions"] == {"astropy": "7.2.4", "numpy": "2.5.5"}, "versions")
    host = data["host"]
    require(host["schedule"] == sha(Path(schedule.__file__)), "pairing")
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "thread limits")
    require(re.fullmatch("[a-f0-9]{40}", host["revision"]), "commit")
    result = data["result"]
    a, b = result["source"]
    require(all(digest(k) for k in (a, b, result["output"])), "state")
    require(a == b, "local and Astropy source state")
    # The FITS-backed input has different strides from the materialized result.
    require((result["output"] == a) == (kind != "events"), "materialization")
    expected = [(i, arm) for i, order in enumerate(ORDER) for arm in order]
    rows = result["records"]
    require(len(rows) == len(expected) == 52, "trial count")
    for r, (i, arm) in zip(rows, expected, strict=True):
        require(type(r["round"]) is int and (r["round"], r["backend"]) == (i, arm), "order")
        require(positive(r["total_ns"]) and positive(r["cpu_ns"]), "duration")
        require(r["digest"] == result["output"], "copy contents")
        hits = int(arm == "scope" or (arm == "local" and kind in ("list", "tuple")))
        audited = type(r["hits"]) is int and r["hits"] == hits
        require(audited if i == 0 else r["hits"] is None, "dispatch")


def collect(folder):
    paths = {(s, k): folder / f"{s}-{k}.json" for s in SIZES for k in KINDS}
    require(set(paths.values()) == set(folder.glob("*.json")), "case list")
    cases = []
    for (size, kind), path in paths.items():
        case = read(path)
        validate(case, size, kind)
        if cases:
            for key in ("binary", "host", "versions"):
                require(case[key] == cases[0][key], key)
        cases.append(case)
    return cases


def verdict(stable, ratio, low, high):
    if not stable:
        return "Inconclusive"
    if low >= 100:
        return "Clears 100×"
    if ratio > 1.05 and low > 1:
        return "Gain"
    if ratio < 1 / 1.05 and high < 1:
        return "Regression"
    return "No clear change"


def analyze(case):
    rows = case["result"]["records"][4:]
    n = len(ORDER) - 1
    idx = np.random.default_rng(SEED).integers(0, n, (10_000, n))

    def matrix(key):
        return np.array([[r[key] for r in rows if r["backend"] == arm] for arm in ARMS])

    times = matrix("total_ns")
    elapsed = np.median(times, axis=1)
    estimates = np.median(times[:, idx], axis=2)
    pairs = {}
    for i, arm in enumerate(ARMS[1:], 1):
        lo, hi = np.percentile(estimates[0] / estimates[i], [2.5, 97.5])
        ratio = elapsed[0] / elapsed[i]
        if arm == "repeat":
            stable = bool(0.95 <= lo <= hi <= 1.05)
            decision = "Stable" if stable else "Inconclusive"
        else:
            decision = verdict(stable, ratio, lo, hi)
        pairs[arm] = dict(ratio=float(ratio), low=float(lo), high=float(hi), decision=decision)
    return dict(
        size=case["size"],
        kind=case["kind"],
        title=LABELS[case["kind"]],
        n=case["n"],
        ms=(elapsed / 1e6).tolist(),
        cpu_ms=(np.median(matrix("cpu_ns"), axis=1) / 1e6).tolist(),
        mib=case["peak_kib"] / 1024,
        hits={r["backend"]: r["hits"] for r in case["result"]["records"][:4]},
        pairs=pairs,
    )


def comparison(pair):
    return f"{pair['ratio']:.3f}× [{pair['low']:.3f}, {pair['high']:.3f}] {pair['decision']}"


def render(cases, data):
    host = cases[0]["host"]
    print("# Fermi LAT table copies\n")
    print("Each row compares identical representations. Original events have 23 columns.")
    print("The other rows copy a prepared 128-bin histogram and one identifier per event")
    print("in its metadata. Their timings exclude product construction and file reads.\n")
    print("Values are stock time divided by test time with paired 95% bootstrap intervals.")
    print("Repeat compares two stock calls. An unstable repeat overrides every speed verdict.")
    print("Scope includes activation and restoration. Local uses the Rastropy Table class.")
    print("On original events and NumPy arrays the local copy delegated to Astropy.\n")
    for size, n in SIZES.items():
        print(f"## {n:,} events\n")
        rows = [x for x in data if x["size"] == size]
        print("| Copy | Repeat | Scope | Local |")
        print("|---|---|---|---|")
        for x in rows:
            ratios = " | ".join(comparison(p) for p in x["pairs"].values())
            print(f"| {x['title']} | {ratios} |")
        print("\nMedian elapsed / CPU milliseconds and peak process RSS including preparation.\n")
        print("| Copy | Stock | Repeat | Scope | Local | MiB |")
        print("|---|---:|---:|---:|---:|---:|")
        for x in rows:
            values = " | ".join(
                f"{wall:.4f} / {cpu:.4f}" for wall, cpu in zip(x["ms"], x["cpu_ms"], strict=True)
            )
            print(f"| {x['title']} | {values} | {x['mib']:.1f} |")
        print()
    print("## Conditions\n")
    print(f"{host['model']}, logical CPU {host['cpus'][0]}, Python {host['python']},")
    print("Astropy 7.2.4 and NumPy 2.5.5. Single numerical thread. The")
    print("[method](METHOD.md) specifies one warmup per arm, 12 paired rounds and")
    print("10,000 whole-round resamples. All 624 copies passed the recorded checks.")
    print("The 12 cases share one source and have no additional project weight.\n")
    print(f"Measured revision `{host['revision']}`. Native library SHA-256")
    print(f"`{cases[0]['binary']}`.")


def chart(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ARCHIVE)
    parser.add_argument("--update-chart", action="store_true")
    args = parser.parse_args()
    cases = collect(args.folder)
    data = [analyze(x) for x in cases]
    if args.update_chart:
        file = HERE / "results.html"
        text, count = re.subn(
            r'(<script id="records" type="application/json">).*?(</script>)',
            lambda m: m[1] + chart(data) + m[2],
            file.read_text(),
            flags=re.DOTALL,
        )
        require(count == 1, "chart data slot")
        file.write_text(text)
    render(cases, data)
