"""Reconstruct and audit all guide and catalog workers, then summarize complete rounds."""

import argparse
import json
import re
from pathlib import Path
from statistics import median

import numpy as np

from benchmarks import schedule_grids as study
from benchmarks.time_objects import require, sha

HERE = Path(__file__).resolve().parent
REVISION = "bf3e281cdfff4c505957daaa86cd996dadc1661f"
BINARY = {
    "previous": "e360c96a3a09232ae42ea1004f5bc945a0d0c1c31e4d4a5eaa750a6b50194514",
    "scope": "01c8496fd9fb160bdca7ed406018ddd5357bc3e7f554c59513d35175b936858c",
}
SHARED = ("source", "lock", "replay", "runtime")
LABEL = dict(
    stock="Stock",
    control="Control",
    previous="Prior scope",
    scope="New scope",
    batched="Larger batches",
)


def collect(raw):
    """Factor out shared state. Figure indices preserve the order and raster per process."""
    data = dict(cases={})
    for case in study.CASES:
        folder = raw / case
        if not folder.is_dir():
            continue
        jobs = study.schedule(case)
        require(len(list(folder.glob("*.json"))) == len(jobs), "missing or extra worker")
        require(not list(folder.glob("*.pending")), "pending worker")
        group = data["cases"][case] = dict(samples=[], figures=[])
        for i, (rnd, arm) in enumerate(jobs, 1):
            file = folder / f"{i:03d}-{rnd:02d}-{arm}.json"
            record = json.loads(file.read_bytes())
            require(
                data.setdefault("revision", record["revision"]) == record["revision"],
                "revision drift",
            )
            row = record["worker"]
            require(study.signature(row) == record["sha256"], "worker digest")
            require(row["job"] == [case, rnd, arm], "file order")
            common = {k: row.pop(k) for k in SHARED}
            require(data.setdefault("environment", common) == common, "environment drift")
            source = row.pop("input")
            require(group.setdefault("input", source) == source, "data changed")
            out = row.pop("output")
            plots = out.pop("figures", None)
            require(group.setdefault("output", out) == out, "observations changed")
            if plots is not None:
                row["plots"] = []
                for fig in plots:
                    if fig not in group["figures"]:
                        group["figures"].append(fig)
                    row["plots"].append(group["figures"].index(fig))
            row["sha256"] = record["sha256"]
            group["samples"].append(row)
    require(data["cases"], "no case directories")
    return data


def restore(case, group, common):
    rows = []
    used = set()
    for sample in group["samples"]:
        point = sample.copy()
        digest = point.pop("sha256")
        out = group["output"].copy()
        if case not in study.SIZES:
            indices = point.pop("plots")
            require(
                all(type(i) is int and 0 <= i < len(group["figures"]) for i in indices),
                "plot index",
            )
            used.update(indices)
            out["figures"] = [group["figures"][i] for i in indices]
        row = dict(point, **common, input=group["input"], output=out)
        require(study.signature(row) == digest, "reconstructed worker digest")
        rows.append(row)
    require(used == set(range(len(group["figures"]))), "unused plot")
    study.validate(rows, case)
    return rows


def audit(data, *, archive=True):
    cases = data["cases"]
    common = data["environment"]
    require(cases and set(cases).issubset(study.CASES), "unknown case")
    require(set(common) == set(SHARED), "metadata")
    require(
        common["source"] == sha(study.__file__) and common["replay"] == study.checks.code(),
        "runner",
    )
    require(common["lock"] == sha(study.STUDY / "consumer/uv.lock"), "consumer lock")
    runtime = common["runtime"]
    require(
        re.fullmatch(r"3\.12\.\d+", runtime[0]) and len(runtime[-1]) == 1, "interpreter and CPU"
    )
    require(runtime[2:-1] == ["7.2.4", "0.10.1", "2.0.1.5", "2.5.5", "3.10.9"], "dependencies")
    require(re.fullmatch("[0-9a-f]{40}", data["revision"]), "revision")
    if archive:
        require(
            list(cases) == list(study.CASES) and data["revision"] == REVISION, "published series"
        )
        require(runtime[0] == "3.12.16" and runtime[-1] == [1], "published worker")
    checked = {}
    builds = {}
    for case, group in cases.items():
        rows = restore(case, group, common)
        checked[case] = rows
        for row in rows:
            arm = row["job"][2]
            if arm in study.SCOPES:
                require(builds.setdefault(arm, row["native"]) == row["native"], "binary drift")
                if arm == "scope":
                    require(
                        row["adapter"] == sha(study.ROOT / "src/rastropy/_observing.py"), "adapter"
                    )
    if archive:
        require(builds == BINARY, "published native identities")
    return checked


def compare(left, right):
    require(len(left) == len(right) and len(left) in (8, 10), "incomplete rounds")
    n = len(left)
    idx = np.random.default_rng(study.SEED).integers(0, n, (10000, n))
    draws = np.median(np.asarray(left)[idx], axis=1) / np.median(np.asarray(right)[idx], axis=1)
    return [median(left) / median(right), *np.percentile(draws, [2.5, 97.5]).tolist()]


def verdict(speed, control):
    aa, left, right = control
    if left < 0.95 or right > 1.05:
        return "inconclusive"
    if speed[1] <= 1 or speed[0] <= 1 + max(0.05, 2 * abs(aa - 1)):
        return "no gain established"
    return "clears 100×" if speed[1] >= 100 else "faster"


def plot_matches(rows):
    # No claim for a raster without at least one corresponding stock example.
    stock = set()
    for r in rows:
        if r["job"][2] in ("stock", "control"):
            stock.update((i, study.signature(f)) for i, f in enumerate(r["output"]["figures"]))
    matches = [
        (i, study.signature(f)) in stock
        for r in rows
        if r["job"][2] == "scope"
        for i, f in enumerate(r["output"]["figures"])
    ]
    return [sum(matches), len(matches)]


def summarize(checked):
    result = {}
    for case, rows in checked.items():
        gate = {r["job"][2]: r["trace"] for r in rows if r["trace"]}
        entry = result[case] = dict(trace=gate)
        if case not in study.SIZES:
            entry["plots"] = plot_matches(rows)
        else:
            entry["accepted"] = rows[0]["output"]["accepted"]
        if case == "original":
            continue
        arms = study.arms(case)
        groups = {arm: [r for r in rows if r["job"][1] and r["job"][2] == arm] for arm in arms}
        ns = {k: [r["elapsed_ns"] for r in g] for k, g in groups.items()}
        aa = compare(ns["stock"], ns["control"])
        results = []
        for arm in arms:
            ratio = compare(ns["stock"], ns[arm])
            results.append(
                dict(
                    arm=arm,
                    label=LABEL[arm],
                    samples=ns[arm],
                    seconds=median(ns[arm]) / 1e9,
                    ratio=ratio,
                    mib=max(r["peak_kib"] for r in groups[arm]) / 1024,
                    verdict={"stock": "reference", "control": "control"}.get(
                        arm, verdict(ratio, aa)
                    ),
                )
            )
        previous = compare(ns["previous"], ns["scope"])
        entry.update(rows=results, previous=previous, verdict=verdict(previous, aa))
    return result


def markdown(summary, revision):
    lines = [
        "# Astroplan observing grids",
        "",
        f"Measured revision `{revision}`.",
        "Median wall times in seconds exclude the separate dispatch gates.",
        "The intervals are paired bootstrap percentiles. Peak memory is the largest",
        "timing worker RSS in MiB. The prior scope uses the earlier eviction policy.",
        "",
        "| Workload | Arm | Seconds | Stock / arm | 95% interval | MiB | Verdict |",
        "|---|---|---:|---:|---:|---:|---|",
    ]

    def interval(r):
        return f"{r[1]:.3f}–{r[2]:.3f}"

    for case, item in summary.items():
        for row in item.get("rows", []):
            ratio = row["ratio"]
            lines.append(
                f"| {case} | {row['label']} | {row['seconds']:.4f} | {ratio[0]:.3f} | "
                f"{interval(ratio)} | {row['mib']:.1f} | {row['verdict']} |"
            )
    lines.extend(
        [
            "",
            "## Prior scope divided by new scope",
            "",
            "| Workload | Ratio | 95% interval | Verdict |",
            "|---|---:|---:|---|",
        ]
    )
    for case, item in summary.items():
        if "previous" in item:
            r = item["previous"]
            lines.append(f"| {case} | {r[0]:.3f} | {interval(r)} | {item['verdict']} |")
    lines.extend(
        [
            "",
            "## Row counts at the unscored gates",
            "",
            "Counts include the one-row ERFA evaluations on full hits. Only calls",
            "entering the exact-date index appear in this table.",
            "",
            "| Workload | Routine | Requested | Prior evaluations | New evaluations |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for case, item in summary.items():
        for name, x in sorted(item["trace"]["scope"].items()):
            old = item["trace"]["previous"][name]
            require(x["requested"] == old["requested"], "different requests")
            lines.append(
                f"| {case} | `{name}` | {x['requested']:,} | "
                f"{old['evaluated']:,} | {x['evaluated']:,} |"
            )
    lines.extend(["", "## Recorded observations", ""])
    for case, item in summary.items():
        if "accepted" in item:
            lines.append(
                f"* {case} accepted {item['accepted']} of {study.SIZES[case]} proposed windows."
            )
        else:
            matching, total = item["plots"]
            lines.append(
                f"* {case} matched a stock raster at the same position for "
                f"{matching} of {total} new-scope plots."
            )
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--raw", type=Path, help="compare original worker files with the archive")
    mode.add_argument("--fresh", type=Path, help="summarize any complete cases in a new run")
    p.add_argument("--publish", action="store_true")
    args = p.parse_args()
    if args.publish and not args.raw:
        p.error("publication requires --raw")
    path = HERE / "measurements.json"
    data = (
        collect(args.raw or args.fresh) if args.raw or args.fresh else json.loads(path.read_bytes())
    )
    verified = audit(data, archive=not args.fresh)
    summary = summarize(verified)
    content = markdown(summary, data["revision"])
    if not args.fresh:
        page = HERE / "results.html"
        prefix, remainder = page.read_text().split('id="data">')
        _, tail = remainder.split("</script>", 1)
        packed = json.dumps(summary, separators=(",", ":"), allow_nan=False)
        html = prefix + 'id="data">' + packed + "</script>" + tail
        for dest, source in [
            (page, html),
            (path, json.dumps(data, indent=2, allow_nan=False) + "\n"),
            (HERE / "REPORT.md", content),
        ]:
            if args.publish:
                dest.write_text(source)
            else:
                require(dest.read_text() == source, dest.name + " drift")
    print(content, end="")


if __name__ == "__main__":
    main()
