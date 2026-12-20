"""Audit raw transit runs before computing any bootstrap intervals."""

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from run import ARMS, CONTROLS, ENGINES, HERE, inputs

from benchmarks import transit_survey as survey
from docs.benchmarks.development272.report import CELLS, hex_digest, read
from docs.benchmarks.development275.schedule import ENV, SEED, orders, require, sha

PRIOR = HERE.parent / "development272/measurements.json"
KERNELS = {
    "previous": "15bb56af5ea87d8831b07c4557ca2ee0b692c3d9a788f106378d32d8879e295e",
    "current": "3dc24248fed256cfb652ef6100c3235e82e9939ac8489a17cbd31591caf07bb7",
}
PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))
TITLES = {
    "elapsed_ns": "Kepler-69 · Full notebook",
    "search_cell_ns": "Kepler-69 · Two search cells",
    **{tier: f"ZTF · {n} " + ("star" if n == 1 else "stars") for tier, n in survey.TIERS.items()},
}
OBS = ("native", "transit", "workers", "clip", "index", "means")
VERSIONS = ["3.12.16", "7.2.4", "2.5.5"]


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def positive(value):
    return type(value) is int and value > 0


def common(record):
    require(record.get("complete") is True, "incomplete benchmark")
    host = record["host"]
    require(
        host["environment"] == ENV
        and len(host["cpus"]) == 1
        and host["python"] == VERSIONS[0]
        and re.fullmatch("[0-9a-f]{40}", host["revision"])
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "host or runtime",
    )
    expected = inputs()
    if host["revision"] == "aefabb7a1f656be3b12027e471742fc34323db0c":
        expected["Cargo.lock"] = sha(HERE.parent / "builds/5efe330/Cargo.lock.txt")
        expected["uv.lock"] = sha(HERE.parent / "builds/5efe330/uv.lock.txt")
    require(record["sources"] == expected and record["kernels"] == KERNELS, "sources")
    for field in ("native", "wheels"):
        hashes = record[field]
        require(
            set(hashes) == set(ENGINES)
            and len(set(hashes.values())) == 2
            and all(map(hex_digest, hashes.values())),
            "build identity",
        )


def check_notebook(record, prior):
    rounds = record["rounds"]
    baseline = prior["notebook"]["rounds"][0]["samples"]["reference"]
    require(record["seed"] == SEED and len(rounds) == 9, "notebook schedule")
    seen = set()
    observation = rounds[0]["samples"]["stock"]["observation"]
    require(hex_digest(observation), "observation digest")
    for i, order in enumerate([list(ARMS), *orders(ARMS, 2)]):
        group = rounds[i]
        samples = group["samples"]
        require(group["index"] == i and order == group["order"], "notebook order")
        require(set(samples) == set(ARMS), "missing job")
        for arm, row in samples.items():
            clocks = row["cell_wall_ns"]
            require(set(clocks) == {f"cell-{c:02}" for c in CELLS}, "missing cell")
            require(
                all(map(positive, clocks.values()))
                and positive(row["elapsed_ns"])
                and row["elapsed_ns"] > row["summed_cell_ns"] == sum(clocks.values())
                and row["search_cell_ns"] == clocks["cell-15"] + clocks["cell-32"],
                "notebook clock",
            )
            terminal = row["terminal_sha256"]
            require(hex_digest(terminal) and terminal not in seen, "reused terminal")
            seen.add(terminal)
            require(
                row["observation"] == observation and row["frontend"] == baseline["frontend"],
                "changed notebook result or versions",
            )
            if arm in CONTROLS:
                require(set(OBS).isdisjoint(row), "control with dispatch")
            else:
                require(
                    row["native"] == record["native"][arm]
                    and row["transit"] == dict(accepted=2, declined=0, restored=True)
                    and row["workers"] == 1
                    and row["clip"] == dict(accepted=1, declined=0, restored=True)
                    and row["index"] == row["means"] == 21,
                    "notebook dispatch",
                )
        checks = {
            f"{a}-{b}": dict(
                terminal_sha256=[samples[k]["terminal_sha256"] for k in (a, b)],
                portable_replay=True,
                selected_observations_match=True,
                different_observations=[],
                numeric_array_references_per_role=15836,
                object_array_references_per_role=17,
                unique_numeric_blobs=[539, 539],
                inline_pngs_reference=9,
                full_state_proven=False,
                speed_qualified=False,
            )
            for a in CONTROLS
            for b in ENGINES
        }
        require(checks == group["checks"], "notebook comparisons")
    return observation == baseline["observation"]


def check_survey(record, prior):
    plan = record["plan"]
    series = record["series"]
    previous = prior["survey"]
    require(
        plan["source"] == record["host"]["revision"]
        and plan["driver"] == sha(Path(survey.__file__))
        and plan["native"] == record["native"]
        and plan["data"] == survey.PINNED_REFERENCE["sha256"]
        and plan["stars"] == previous["plan"]["stars"]
        and [plan["cpu"]] == record["host"]["cpus"]
        and plan["seed"] == survey.SEED
        and plan["tiers"] == list(survey.TIERS)
        and set(series) == set(survey.TIERS),
        "survey plan",
    )
    same = {}
    for tier, rows in series.items():
        require(
            [(r["index"], r["arm"]) for r in rows] == list(survey.schedule(tier)),
            f"launch order for {tier}",
        )
        first = rows[0]
        older = previous["series"][tier][0]
        require(
            first["versions"] == VERSIONS
            and first["input"] == older["input"]
            and first["warnings"] == older["warnings"]
            and hex_digest(first["output"]["sha256"])
            and first["output"]["peaks"] == older["output"]["peaks"],
            "survey inputs or selected events",
        )
        same[tier] = first["output"] == older["output"]
        for row in rows:
            survey.check_row(row, first, tier, row["arm"], plan["native"])
            for field in ("cpu_ns", "elapsed_ns", "rss_kib"):
                require(positive(row[field]), field)
    return same


def audit(records):
    require(records and records.keys() <= {"kepler", "ztf"}, "unknown run")
    prior = read(PRIOR)
    history = {}
    for name, record in records.items():
        common(record)
        if name == "kepler":
            history[name] = check_notebook(record, prior)
        else:
            history.update(check_survey(record, prior))
    if len(records) == 2:
        for field in ("native", "wheels", "kernels", "host", "sources"):
            require(records["kepler"][field] == records["ztf"][field], f"mixed {field}")
    return history


def ratio(values, boot):
    low, high = np.percentile(np.median(values[boot], axis=1), [2.5, 97.5])
    return dict(ratio=float(np.median(values)), low=float(low), high=float(high))


def classify(pair, stable):
    if not stable:
        return "Inconclusive"
    if pair["low"] >= 100:
        return "At least 100×"
    if pair["ratio"] > 1.05 and pair["low"] > 1:
        return "Gain"
    if pair["ratio"] < 1 / 1.05 and pair["high"] < 1:
        return "Regression"
    return "Inconclusive"


def summarize(name, times, rss=None):
    require(all(len(t) == 8 for t in times.values()), "incomplete rounds")
    boot = np.random.default_rng(2782026).integers(0, 8, size=(10000, 8))
    pairs = [ratio(np.asarray(times[a]) / times[b], boot) for a, b in PAIRS]
    control = pairs[-1]
    stable = control["low"] >= 0.95 and control["high"] <= 1.05
    control["decision"] = "Stable" if stable else "Unstable"
    for p in pairs[:-1]:
        p["decision"] = classify(p, stable)
    return dict(
        title=TITLES[name],
        seconds={arm: float(np.median(times[arm]) / 1e9) for arm in ARMS},
        rss=rss,
        pairs=pairs,
        stable=stable,
    )


def analyze(records):
    history = audit(records)
    rows = []
    if "kepler" in records:
        groups = records["kepler"]["rounds"][1:]
        for clock in ("elapsed_ns", "search_cell_ns"):
            times = {arm: [g["samples"][arm][clock] for g in groups] for arm in ARMS}
            rows.append(summarize(clock, times))
    if "ztf" in records:
        for tier in survey.TIERS:
            timed = records["ztf"]["series"][tier][4:]
            runs = {arm: [r for r in timed if r["arm"] == arm] for arm in ARMS}
            times = {arm: [r["elapsed_ns"] for r in runs[arm]] for arm in ARMS}
            rss = {arm: max(r["rss_kib"] for r in runs[arm]) / 1024 for arm in ARMS}
            rows.append(summarize(tier, times, rss))
    return rows, history


def render(records):
    rows, history = analyze(records)
    host = next(iter(records.values()))["host"]
    print("# Transit search measurements\n")
    print(f"Measured `{host['revision']}` on {host['model']}, Python {host['python']}.")
    print("Each endpoint has eight paired rounds following a separate correctness run.")
    print("Times are medians in seconds. Ratios use paired samples, so they can differ")
    print("from dividing the displayed medians. Intervals are 95% bootstrap estimates.\n")
    print("| Endpoint | Astropy | Control | Previous | Current | Maximum current RSS MiB |")
    print("|---|---:|---:|---:|---:|---:|")
    for row in rows:
        cells = " | ".join(f"{row['seconds'][k]:.5f}" for k in ARMS)
        memory = "—" if row["rss"] is None else f"{row['rss']['current']:.1f}"
        print(f"| {row['title']} | {cells} | {memory} |")
    for j, (baseline, candidate) in enumerate(PAIRS):
        print(f"\n## {baseline.capitalize()} divided by {candidate}\n")
        print("| Endpoint | Median | Interval | Decision |")
        print("|---|---:|---:|---|")
        for row in rows:
            p = row["pairs"][j]
            print(
                f"| {row['title']} | {p['ratio']:.3f}× | {p['low']:.3f}–{p['high']:.3f}× "
                f"| {p['decision']} |"
            )
    print("\n## Observation checks\n")
    print("All measured arms matched their same-host reference for the recorded outputs.")
    print("Matching the archived stock outputs from the earlier study is a separate check.\n")
    for case in ("kepler", *survey.TIERS):
        if case in history:
            answer = "matched" if history[case] else "differed"
            print(f"* {case.capitalize()} output digests {answer} across studies.")
    if "kepler" in records:
        paths = read(HERE / "paths.json")
        obs = records["kepler"]["rounds"][0]["samples"]["stock"]["observation"]
        if paths["translated"] == obs and not history["kepler"]:
            print("\nThe earlier Kepler digest matches after changing only the checkout")
            print("prefix of 295 FITS filenames. See the [path comparison](paths.json).")
        stock = [r["samples"]["stock"] for r in records["kepler"]["rounds"][1:]]
        limit = np.median(
            [r["elapsed_ns"] / (r["elapsed_ns"] - r["search_cell_ns"]) for r in stock]
        )
        print("\n## Limit of the two-cell optimization\n")
        print(f"Removing both search cells entirely would give a median {limit:.2f}×")
        print("on the stock notebook if all other costs stayed fixed. This hypothetical")
        print("limit includes process startup and measurement overhead.")
    print("\nSee [the measurement protocol](METHOD.md) for boundaries and limitations.")


def collect(folder):
    return {
        name: read(path)
        for name in ("ztf", "kepler")
        if (path := folder / f"{name}.json").is_file()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path, help="Read a replay's records directory")
    args = parser.parse_args()
    render(collect(args.fresh) if args.fresh else read(HERE / "measurements.json"))
