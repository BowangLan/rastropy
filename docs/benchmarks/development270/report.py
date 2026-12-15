"""Rebuild every Astroplan worker record and calculate the registered statistics."""

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path
from statistics import median

import numpy as np

HERE = Path(__file__).resolve().parent
ARMS = ["stock", "control", "scope", "local", "unique"]
TIERS = {"medium": (8192, 32), "large": (65536, 101), "super": (732246, 309)}
SEED = 20261216
NATIVE = "e360c96a3a09232ae42ea1004f5bc945a0d0c1c31e4d4a5eaa750a6b50194514"
REVISION = "039b03442d3bc252c6455f070977da5c3b092836"
FILE = "7784502c65d081324991a1e26a0d353c90f711590a32754d3d5e39d24af77ffb"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def signature(obj):
    return sha(json.dumps(obj, sort_keys=True, allow_nan=False).encode())


def order(tier):
    base = ["stock", "control", "unique", "scope", "local"]
    rows = []
    for offset in range(5):
        rows.append([ARMS[(ARMS.index(name) + offset) % 5] for name in base])
    rows.extend([row[::-1] for row in rows])
    random.Random(SEED + list(TIERS).index(tier)).shuffle(rows)
    for column in zip(*rows, strict=True):
        check(Counter(column) == Counter(ARMS * 2), "unbalanced positions")
    edges = Counter(pair for row in rows for pair in pairwise(row))
    check(edges == Counter({p: 2 for p in permutations(ARMS, 2)}), "unbalanced transitions")
    return [(rnd, arm) for rnd, row in enumerate(rows, 1) for arm in row]


def collect(raw, tiers=TIERS):
    archive = {"observations": {}, "routes": {}, "samples": []}
    for tier in tiers:
        directory = raw / tier
        check(
            len(list(directory.glob("*.json"))) == 50 and not list(directory.glob("*.pending")),
            "incomplete tier",
        )
        states = archive["observations"][tier] = {}
        paths = archive["routes"][tier] = {}
        for i, (rnd, arm) in enumerate(order(tier), 1):
            p = directory / f"{i:03d}-{rnd:02d}-{arm}.json"
            record = json.loads(p.read_bytes())
            row = record["worker"]
            check(signature(row) == record["sha256"], "raw worker hash")
            check(
                archive.setdefault("environment", record["environment"]) == record["environment"],
                "environment changed",
            )
            check(
                archive.setdefault("runtime", row["runtime"]) == row["runtime"], "runtime changed"
            )
            check((row["tier"], row["arm"]) == (tier, arm), "raw schedule")
            check((row["native"] is not None) == (arm in ("scope", "local")), "raw native")
            if row["native"] is not None:
                check(
                    archive.setdefault("native", row["native"]) == row["native"], "native changed"
                )
            group = "unique" if arm == "unique" else "full"
            state = row["observations"]
            check(states.setdefault(group, state) == state, "raw observations")
            check(paths.setdefault(arm, row["routes"]) == row["routes"], "raw dispatch")
            point = {
                k: row[k] for k in ("elapsed_ns", "phase_ns", "cpu_ns", "peak_kib", "arm", "tier")
            }
            point.update(round=rnd, sha256=record["sha256"])
            archive["samples"].append(point)
    return archive


def observations(states, tier):
    n, epochs = TIERS[tier]
    check(set(states) == {"full", "unique"}, "observation groups")
    a, b = states["full"], states["unique"]
    check(a["output"][-1] == b["output"][-1] and a["mjd"] == b["mjd"], "alternative values")
    check(
        a["extrema"] == b["extrema"] and 0 <= a["extrema"][0] < a["extrema"][1] <= 1,
        "fraction limits",
    )
    for name, state in states.items():
        full = name == "full"
        check(state["epochs"] == epochs and state["warnings"] == [], "date count or warnings")
        check(state["mjd"][:4] == ["ndarray", "<f8", [n], [8]], "input dates")
        check(
            state["output"][:-1] == ["ndarray", "<f8", [n], [8], 1283 if full else 1287],
            "fraction layout",
        )
        clock = state["time"]
        check(clock["type"] == ["astropy.time.core", "Time"], "clock type")
        check(clock["params"] == ["utc", "mjd", 6, "*", "*", False], "clock parameters")
        check(clock["cache"] == [["scale", ["tdb", "tt", "utc"]]], "scale cache")
        check(set(clock["scales"]) == {"utc", "tt", "tdb"}, "time scales")
        check(clock["parts"] == clock["scales"]["utc"], "UTC identity")
        for parts in clock["scales"].values():
            check(len(parts) == 2, "Julian dates")
            for item in parts:
                check(item[:4] == ["ndarray", "<f8", [n if full else epochs], [8]], "clock layout")
                check(len(bytes.fromhex(item[-1])) == 32, "date hash")


def verify(data, root, *, fresh=False):
    env = data["environment"]
    check(
        (env["rounds"], env["seed"], env["input"]) == (10, SEED, FILE),
        "study identity",
    )
    check(env["source"] == sha((root / "benchmarks/lunar.py").read_bytes()), "worker code")
    study = root / "docs/benchmarks/development270"
    check(env["lock"] == sha((study / "consumer/uv.lock").read_bytes()), "consumer lock")
    runtime = data["runtime"]
    check(
        re.fullmatch(r"3\.12\.\d+", runtime[0])
        and runtime[2:7] == ["7.2.4", "2.5.5", "2.0.1.5", "23.0.0", "0.10.1"],
        "runtime",
    )
    check(runtime[-1] == env["cpu"] and len(runtime[-1]) == 1, "single CPU")
    check(type(runtime[-1][0]) is int and runtime[-1][0] >= 0, "CPU number")
    check(re.fullmatch("[0-9a-f]{40}", env["revision"]), "revision")
    check(re.fullmatch("[0-9a-f]{64}", data["native"]), "native binary")
    tiers = [t for t in TIERS if t in data["observations"]] if fresh else list(TIERS)
    if not fresh:
        check(env["revision"] == REVISION and runtime[0] == "3.12.16", "archived study")
        check(env["cpu"] == [1] and data["native"] == NATIVE, "archived CPU or native binary")
    check(tiers and len(data["samples"]) == 50 * len(tiers), "incomplete archive")
    check(set(data["observations"]) == set(data["routes"]) == set(tiers), "tiers")
    index = 0
    for tier in tiers:
        states = data["observations"][tier]
        observations(states, tier)
        routes = data["routes"][tier]
        check(set(routes) == set(ARMS), "arms")
        for arm in ("stock", "control", "unique"):
            check(routes[arm] == [], "control dispatch")
        for arm, why in (("scope", "light time"), ("local", "geocentric")):
            check(["coordinates.get_body", "rust", why, 1] in routes[arm], "body dispatch")
            check(["time.scale", "rust", "utctdb", 1] in routes[arm], "TDB dispatch")
        check(
            ["coordinates.get_sun", "rust", "distinct TDB dates", 1] in routes["local"],
            "Sun dispatch",
        )
        for rnd, arm in order(tier):
            point = data["samples"][index]
            index += 1
            check((point["tier"], point["round"], point["arm"]) == (tier, rnd, arm), "job order")
            check(
                all(
                    type(point[k]) is int and point[k] > 0
                    for k in ("elapsed_ns", "cpu_ns", "phase_ns", "peak_kib")
                ),
                "worker metrics",
            )
            check(point["phase_ns"] <= point["elapsed_ns"], "nested time")
            computed = {k: v for k, v in point.items() if k not in ("round", "sha256")}
            computed.update(
                runtime=runtime,
                routes=routes[arm],
                observations=states["unique" if arm == "unique" else "full"],
                native=data["native"] if arm in ("scope", "local") else None,
            )
            check(signature(computed) == point["sha256"], "reconstructed worker")


def compare(a, b):
    indices = np.random.default_rng(SEED).integers(0, len(a), size=(10000, len(a)))
    ratios = np.median(np.asarray(a)[indices], axis=1) / np.median(np.asarray(b)[indices], axis=1)
    return [median(a) / median(b), *np.percentile(ratios, [2.5, 97.5]).tolist()]


def verdict(speed, control):
    ratio, lo, _ = speed
    aa, left, right = control
    if left < 0.95 or right > 1.05 or lo <= 1 or ratio <= 1 + max(0.05, 2 * abs(aa - 1)):
        return "inconclusive"
    return "clears 100×" if lo >= 100 else "faster"


def summary(data, tiers=TIERS):
    rows = []
    for tier in tiers:
        n, epochs = TIERS[tier]
        groups = [
            [p for p in data["samples"] if p["tier"] == tier and p["arm"] == arm] for arm in ARMS
        ]
        check(all(len(g) == 10 for g in groups), "paired samples")
        ns = [[p["elapsed_ns"] for p in g] for g in groups]
        ratios = [compare(ns[0], g) for g in ns]
        rows.append(
            dict(
                tier=tier,
                n=n,
                epochs=epochs,
                ns=ns,
                ratio=ratios,
                medians=[median(g) for g in ns],
                cpu=[median(p["cpu_ns"] for p in g) for g in groups],
                phase=[median(p["phase_ns"] for p in g) for g in groups],
                memory=[max(p["peak_kib"] for p in g) / 1024 for g in groups],
                outcomes=[
                    "reference",
                    "control",
                    verdict(ratios[2], ratios[1]),
                    verdict(ratios[3], ratios[1]),
                    "different state",
                ],
            )
        )
    return rows


def markdown(rows, provenance=None):
    lines = [
        "# Astroplan lunar illumination",
        "",
        "Each median uses ten independent processes. Times are milliseconds.",
        "Intervals use 10,000 bootstrap samples of paired rounds. Peak RSS",
        "is the largest worker peak in MiB. Phase time is inside total time.",
        "The Unique arm only matches fraction values and input dates.",
        "",
        provenance
        or "[Protocol](METHOD.md) · [Records](measurements.json) · "
        "[Interactive chart](results.html)",
        "",
        "| Tier | Arm | Wall | CPU | Phase | Peak RSS | Stock / arm | 95% interval | Verdict |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for v in rows:
        for i, arm in enumerate(ARMS):
            ratio, lo, hi = v["ratio"][i]
            lines.append(
                f"| {v['tier']} | {arm} | {v['medians'][i] / 1e6:,.2f} | "
                f"{v['cpu'][i] / 1e6:,.2f} | {v['phase'][i] / 1e6:,.2f} | {v['memory'][i]:.1f} | "
                f"{ratio:.3f} | {lo:.3f}–{hi:.3f} | {v['outcomes'][i]} |"
            )
    return "\n".join([*lines, ""])


def summarize_run(directory):
    tiers = [tier for tier in TIERS if (directory / tier).is_dir()]
    check(tiers, "no tier directories")
    data = collect(directory, tiers)
    verify(data, HERE.parents[2], fresh=True)
    env = data["environment"]
    provenance = (
        f"Fresh run on CPU {env['cpu'][0]} with Python {data['runtime'][0]}. "
        f"Revision `{env['revision']}`. Native SHA-256 `{data['native']}`."
    )
    return markdown(summary(data, tiers), provenance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--summarize-run", type=Path, help="verify and summarize a new run")
    args = parser.parse_args()
    if args.summarize_run:
        if args.raw or args.generate:
            parser.error("--summarize-run is separate from the archived study")
        print(summarize_run(args.summarize_run), end="")
        return
    path = HERE / "measurements.json"
    data = collect(args.raw) if args.raw else json.loads(path.read_bytes())
    verify(data, HERE.parents[2])
    rows = summary(data)
    content = markdown(rows)
    page = HERE / "results.html"
    prefix, body = page.read_text().split('id="data">')
    _, suffix = body.split("</script>", 1)
    html = (
        prefix
        + 'id="data">'
        + json.dumps(rows, separators=(",", ":"), allow_nan=False)
        + "</script>"
        + suffix
    )
    for f, s in [
        (path, json.dumps(data, indent=2, allow_nan=False) + "\n"),
        (HERE / "REPORT.md", content),
        (page, html),
    ]:
        if args.generate:
            f.write_text(s)
        else:
            check(f.read_text() == s, f.name + " out of sync")
    print(content)


if __name__ == "__main__":
    main()
