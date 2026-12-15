"""Extract portable records and recompute all performance verdicts offline."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

ROOT = Path(__file__).parent
TIERS = ("medium", "large", "super")
CASES = ("unit_search_si", "unit_search_cgs", "critical_density_grid", "gammapy_pwn")
EXPECTED = {
    "medium": (64, 32, 3125, 8, 12500),
    "large": (256, 64, 15625, 16, 62500),
    "super": (1024, 96, 105783, 32, 312500),
}
CATALOG = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
PARITY = dict(status="passed_on_benchmark_input", rtol=0, atol=0, warnings=[])


def require(test, detail):
    if not test:
        raise ValueError(detail)


def extract(directory):
    data = dict(files={}, records=[])
    for tier in TIERS:
        for group in ("search", "grid", "nebula"):
            path = directory / f"{group}-{tier}.json"
            raw = path.read_bytes()
            source = json.loads(raw)
            m = source["metadata"]
            require(m["git_dirty"] is False and len(m["affinity"]) == 1, path)
            require(m["repeats"] == 7 and m["warmups"] == 1 and m["seed"] == 20261206, path)
            require(m["benchmark_options"]["tier"] == tier, path)
            if group == "grid":
                require(m["sources"]["sdss_dr7"]["sha256"] == CATALOG, path)
            common = {
                k: m[k]
                for k in (
                    "source_sha256",
                    "python",
                    "platform",
                    "versions",
                    "uv",
                    "thread_environment",
                    "native_build",
                    "native_binary_sha256",
                    "runtime_sha256",
                    "affinity",
                    "seed",
                    "repeats",
                    "warmups",
                    "total_memory_mib",
                )
            }
            require(data.setdefault("environment", common) == common, path)
            data["files"][path.name] = dict(
                sha256=hashlib.sha256(raw).hexdigest(), commit=m["git_commit"]
            )
            data["records"].extend(source["results"])
    raw = (directory / "guards.json").read_bytes()
    data["files"]["guards.json"] = dict(
        sha256=hashlib.sha256(raw).hexdigest(), commit=json.loads(raw)["metadata"]["git_commit"]
    )
    data["guards"] = json.loads(raw)["results"]
    return data


def interval(a, b, seed):
    paired = np.random.default_rng(seed).integers(0, 7, (2000, 7))
    ratios = np.median(np.asarray(a)[paired], axis=1) / np.median(np.asarray(b)[paired], axis=1)
    return np.percentile(ratios, [2.5, 97.5]).tolist()


def check_record(record, env):
    case = record["case"]
    tier = record["tier"]
    key = f"{case} {tier}"
    searches, models, z, tracks, ages = EXPECTED[tier]
    recipe = record["fixture"]
    require(recipe["scope_inside_clock"] and recipe["project_votes"] == 0, key)
    require(record["parity"] == PARITY and record["status"] == "passed", key)
    for name in ("runtime_sha256", "source_sha256"):
        require(record[name] == env[name], key)
    system = "si" if case == "unit_search_si" else "cgs"
    dispatch = record["dispatch"]
    require(
        len(dispatch) == 2
        and all(d["operation"] == "units.CompositeUnit." + system for d in dispatch),
        key,
    )
    calls = {d["backend"]: d["calls"] for d in dispatch}
    require(calls["astropy"] == 1, key)
    if case == "critical_density_grid":
        require(recipe["source_sha256"] == CATALOG and recipe["observations"], key)
        require((recipe["models"], recipe["redshifts"]) == (models, z), key)
        require(record["elements"] == models * z and calls["cache"] == models - 1, key)
    elif case == "gammapy_pwn":
        require(recipe["gammapy"] == "2.2" and recipe["fresh_solvers"], key)
        require((recipe["models"], recipe["ages_per_model"]) == (tracks, ages), key)
        require(record["elements"] == tracks * ages and calls["cache"] >= 4 * tracks, key)
    else:
        require(record["elements"] == searches and calls["cache"] == searches - 1, key)

    timings = record["timings"]
    seconds = {k: t["seconds"] for k, t in timings.items()}
    for k, values in seconds.items():
        require(len(values) == 7 and all(np.isfinite(v) and v > 0 for v in values), key)
        require(median(values) == timings[k]["median_seconds"], key)
    a, b, c = (seconds[k] for k in ("astropy", "astropy_control", "rastropy"))
    speedup = median(a) / median(c)
    aa = median(a) / median(b)
    seed = env["seed"]
    lo, hi = interval(a, c, seed)
    require(record["aa_ratio"] == aa and record["speedup"] == speedup, key)
    require(record["aa_bootstrap_95_interval"] == interval(a, b, seed), key)
    require(record["speedup_bootstrap_95_interval"] == [lo, hi], key)
    require(record["aa_screen"] == ("passed" if abs(aa - 1) <= 0.05 else "failed"), key)
    verdict = "inconclusive"
    if abs(aa - 1) <= 0.05 and abs(speedup - 1) > max(0.05, 2 * abs(aa - 1)):
        if lo > 1 and speedup > 1:
            verdict = "faster"
        if hi < 1 and speedup < 1:
            verdict = "slower"
    require(record["performance_verdict"] == verdict, key)
    alt = "—"
    if case.startswith("unit_search"):
        hoist = seconds["control:hoist_unit"]
        ctrl = record["algorithm_controls"]["hoist_unit"]
        require(ctrl["parity"] == PARITY, key)
        require(ctrl["rastropy_speedup_vs_control"] == median(hoist) / median(c), key)
        require(ctrl["rastropy_vs_control_bootstrap_95_interval"] == interval(hoist, c, seed), key)
        alt = f"{median(hoist) * 1000:.2f}"
    return (
        f"| `{case}` | {tier} | {record['elements']:,} | {median(a) * 1000:.2f} | "
        f"{median(c) * 1000:.2f} | {alt} | {aa:.3f} | {speedup:.2f}× | "
        f"{lo:.2f}–{hi:.2f} | {verdict} |"
    )


def report(data):
    env = data["environment"]
    expect = [(case, tier) for tier in TIERS for case in CASES]
    require([(r["case"], r["tier"]) for r in data["records"]] == expect, "incomplete matrix")
    require((env["repeats"], env["seed"], env["warmups"]) == (7, 20261206, 1), "protocol")
    guards = data["guards"]
    require(len(guards) == 4 and {g["case"] for g in guards} == set(CASES), "missing guard")
    require(all(g["status"] == "skipped" and g["tier"] == "extreme" for g in guards), "guard")
    rows = [check_record(r, env) for r in data["records"]]
    return "\n".join(
        (
            "# Unit conversion measurements",
            "",
            "Times are medians in milliseconds. A/A compares the two stock Astropy arms.",
            "The ratio compares stock Astropy with the scope. The interval resamples",
            "seven paired rounds. The hoisted column uses one Astropy unit per batch.",
            "See [method and scope](README.md) and [individual rounds](measurements.json).",
            "",
            "| Case | Tier | Count | Stock | Scope | Hoist | A/A | Ratio | 95% CI | Verdict |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
            *rows,
            "",
        )
    )


def chart(data):
    values = []
    for r in data["records"]:
        times = r["timings"]
        order = ("astropy", "astropy_control", "rastropy", "control:hoist_unit")
        samples = [[1000 * x for x in times[k]["seconds"]] for k in order if k in times]
        values.append(
            dict(
                case=r["case"],
                tier=r["tier"],
                n=r["elements"],
                ci=r["speedup_bootstrap_95_interval"],
                aa=r["aa_ratio"],
                ratio=r["speedup"],
                verdict=r["performance_verdict"],
                samples=samples,
            )
        )
    return json.dumps(values, separators=(",", ":"), allow_nan=False)


def chart_parts(path):
    head, rest = path.read_text().split('id="samples">')
    old, tail = rest.split("</script>", 1)
    return head + 'id="samples">', old, "</script>" + tail


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", type=Path)
    args = parser.parse_args()
    archive = ROOT / "measurements.json"
    table = ROOT / "REPORT.md"
    preview = ROOT / "results.html"
    if args.extract:
        data = extract(args.extract)
        text = report(data)
        archive.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        table.write_text(text)
        if preview.exists():
            head, _, tail = chart_parts(preview)
            preview.write_text(head + chart(data) + tail)
    else:
        data = json.loads(archive.read_bytes())
        text = report(data)
        require(chart_parts(preview)[1] == chart(data), "stale chart")
        require(table.read_text() == text, "stale table")
    print(text)


if __name__ == "__main__":
    main()
