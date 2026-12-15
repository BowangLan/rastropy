"""Cross-check original CCD observations, then publish and independently audit the samples."""

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import median

import numpy as np

ROOT = Path(__file__).parent
GUIDE, FRAME = "ccdproc_reduction", "lfc_cosmicray"
SHAPES = {"medium": (512, 544), "large": (1536, 1568), "super": (4128, 2080)}
CASES = [(GUIDE, "medium", False), (GUIDE, "medium", True), *((FRAME, t, False) for t in SHAPES)]
MANUAL = "76abd091dbedbbeed0a494f37c260ae3890946bbc430f5ed76b138c969d4bb0e"
SLICE = "e88a90730f98a933ffdf46bec10eda008085ba2fd1d2061920f3b36ad5935e00"
BLOCKS = "154c387390195e90e5aa3fd6958006865e963b2c02879e2868bc61c4c2a3b023"
LFC = "d0322c84eeecb7f35485d0ef36b0cb87f2c2db5423bcec67f44f6d43048a41ab"
ARMS = ("astropy", "astropy_control", "rastropy")
SINGLE = "control:single_scipy"
PROTOCOL = (7, 1, 20261206)
CONFIRMATION = (31, 2, 20261215)
PARITY = dict(status="passed_on_benchmark_input", rtol=0, atol=0, warnings=[])
KEYS = ("source_sha256", "runtime_sha256", "inputs_sha256")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def artifacts(folder, pointer, row, role):
    p = folder / "manifest.json"
    require(digest(p) == pointer["manifest_sha256"], p)
    m = json.loads(p.read_bytes())
    for k in ("case", "tier", "fixture", "elements", *KEYS):
        require(m["metadata"][k] == row[k], (p, k))
    require(m["metadata"]["seed"] == row["seed"], p)
    require(
        m["metadata"].get("control_label") == ("single_scipy" if role == "control" else None), p
    )
    require(len(m["blobs"]) == pointer["blob_count"], p)
    for sha, blob in m["blobs"].items():
        f = folder / "blobs" / (sha + ".npy")
        require(sha == blob["sha256"] == digest(f), f)
        require(blob["bytes"] == f.stat().st_size and blob["allow_pickle"] is False, f)
    outputs = m["outputs"]
    require(outputs["astropy"] == outputs[role], p)
    hashes = {
        k: {name: x["blob"] for name, x in side["items"].items()} for k, side in outputs.items()
    }
    items = hashes["astropy"]
    require(set(items.values()) == set(m["blobs"]), p)

    def values(label):
        return np.load(folder / "blobs" / (items[label] + ".npy"), allow_pickle=False)

    guide = row["case"] == GUIDE
    message = b"WARNING:root:Negative values in array will be replaced with nan\n"
    require(values("log").tobytes() == message * (2 if guide else 1), p)
    state = json.loads(values("state").tobytes())
    if guide:
        require(len(state["steps"]) == 31 and len(state["pcg64"]) == 3, p)
        require(state["mt_before.state"] == state["mt_after.state"], p)
        require(not values("stdout").size and not values("stderr").size, p)
        mask = "10.cr_cleaned.mask"
    else:
        mask = "clean.mask"
        require(
            state["trim.data"][2] == [row["fixture"]["shape"][0], row["fixture"]["shape"][1] - 32],
            p,
        )
    flags = values(mask)
    require(flags.size == row["elements"] and flags.max() <= 1, p)
    return dict(manifest_sha256=digest(p), arrays=hashes, flagged=int(flags.sum()))


def journal(path, row):
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    require([e["sequence"] for e in events] == list(range(len(events))), path)
    require(events[-1]["event"] == "worker_completed", path)
    orders = [e["order"] for e in events if e["event"] == "round_end"]
    samples = [e for e in events if e["event"] == "sample_end"]
    count = len(row["timings"])
    require(len(orders) == row["repeats"] and len(samples) == len(orders) * count, path)
    for i, e in enumerate(samples):
        r, j = divmod(i, count)
        require((e["round"], e["position"], e["backend"]) == (r, j, orders[r][j]), path)
        require(e["seconds"] == row["timings"][e["backend"]]["seconds"][r], path)
    return dict(sha256=digest(path), orders=orders)


def extract(root):
    data = dict(records=[])
    for case, tier, confirm in CASES:
        base = root / "confirmation" if confirm else root
        path = base / "results" / f"{case}-{tier}.json"
        report = json.loads(path.read_bytes())
        meta = report["metadata"]
        require(meta["git_dirty"] is False and len(meta["affinity"]) == 1, path)
        (source,) = meta["sources"].values()
        require(source["sha256"] == (MANUAL if case == GUIDE else LFC), path)
        env = {
            k: meta[k]
            for k in (
                "git_commit",
                "source_sha256",
                "runtime_sha256",
                "native_binary_sha256",
                "native_build",
                "lock_sha256",
                "python",
                "rustc",
                "platform",
                "versions",
                "uv",
                "thread_environment",
                "affinity",
                "total_memory_mib",
            )
        }
        require(data.setdefault("environment", env) == env, path)
        (row,) = report["results"]
        require((row["case"], row["tier"]) == (case, tier), path)
        row.update(
            confirmation=confirm,
            original_sha256=digest(path),
            **{k: meta[k] for k in ("repeats", "seed", "warmups")},
        )
        receipts = row.pop("parity_artifacts")
        folder = base / "outputs" / case / tier
        row["gate"] = artifacts(folder / "primary", receipts["primary"], row, "rastropy")
        if case == FRAME:
            control = receipts["controls"]["single_scipy"]
            row["control_gate"] = artifacts(folder / "control-0000", control, row, "control")
        row["journal"] = journal(base / "events" / case / tier / "timing/events.jsonl", row)
        for k in (
            "events_path",
            "events_dir",
            "event_journals",
            "ztf_batch_objects",
            "parity_artifacts_dir",
        ):
            del row[k]
        for v in row["memory"].values():
            del v["events_path"], v["ztf_batch_objects"]
        data["records"].append(row)
    guards = root / "results/guards.json"
    g = json.loads(guards.read_bytes())
    require(
        g["metadata"]["git_commit"] == env["git_commit"] and not g["metadata"]["git_dirty"], guards
    )
    (skip,) = g["results"]
    data["guard"] = {k: skip[k] for k in ("case", "tier", "status", "reason")}
    data["guard"]["original_sha256"] = digest(guards)
    return data


def interval(a, b, seed):
    n = len(a)
    pairs = np.random.default_rng(seed).integers(0, n, (2000, n))
    ratios = np.median(np.asarray(a)[pairs], axis=1) / np.median(np.asarray(b)[pairs], axis=1)
    return np.percentile(ratios, [2.5, 97.5]).tolist()


def check_gate(row):
    label = row["case"]
    f = row["fixture"]
    gate = row["gate"]
    primary = gate["arrays"]["astropy"]
    require(primary == gate["arrays"]["rastropy"], "candidate hashes")
    require(all(len(bytes.fromhex(v)) == 32 for v in primary.values()), "invalid hash")
    require(f["scope_inside_clock"] and f["project_votes"] == 0, label)
    require([f[k] for k in ("mbox", "gbox", "rbox")] == [11, 5, 11], label)
    require(f["observations"] is (label == FRAME) and f["ccdproc"] == "2.5.1", label)
    require(f["scipy"] == "1.18.1" and row["elements"] == math.prod(f["shape"]), label)
    require(row["status"] == "passed" and row["parity"] == PARITY, label)
    require(not row["forwarded_astropy"] and row["backends"] == ["rust"], label)
    require(row["backend"] == "rust", label)
    (call,) = row["dispatch"]
    require(
        (call["operation"], call["calls"], call["backend"])
        == ("ccdproc.cosmicray_median", 1, "rust"),
        label,
    )
    if label == GUIDE:
        require(
            (f["guide_sha256"], f["slice_sha256"], f["code_sha256"]) == (MANUAL, SLICE, BLOCKS),
            "selection",
        )
        require(
            (f["blocks"], f["root_seed"], f["legacy_seed"]) == (31, 20261209143, 20261210), label
        )
        require(f["shape"] == [100, 232] and len(primary) == 62, label)
        require(0 <= gate["flagged"] <= row["elements"], "guide mask count")
        require(primary["mt_before"] == primary["mt_after"], "RNG changed")
        for name in (
            "state",
            "stdout",
            "stderr",
            "log",
            "09.cr_cleaned.mask",
            "10.cr_cleaned.mask",
            "30.nccd.data",
            "30.nccd.sigma",
        ):
            require(name in primary, name)
    else:
        require(f["frame_sha256"] == LFC and tuple(f["shape"]) == SHAPES[row["tier"]], label)
        require(f["selection"] == "first rows and rightmost columns", "crop")
        require((f["overscan_columns"], f["gain"], f["readnoise"]) == (32, 1.1, 5.0), label)
        other = row["control_gate"]
        require(
            primary == other["arrays"]["astropy"] == other["arrays"]["control"], "control hashes"
        )
        require(0 < gate["flagged"] == other["flagged"] <= row["elements"], "mask count")
        arrays = {f"{k}.{v}" for k in ("clean", "trim") for v in ("data", "mask", "sigma")}
        require(set(primary) == arrays | {"log", "state"}, label)


def check_record(row, env):
    check_gate(row)
    name, tier = row["case"], row["tier"]
    protocol = CONFIRMATION if row["confirmation"] else PROTOCOL
    n, warm, seed = protocol
    require((row["repeats"], row["warmups"], row["seed"]) == (n, warm, seed), "protocol")
    require(all(env[k] == row[k] for k in KEYS[:2]), "identity")
    arms = ARMS if name == GUIDE else (*ARMS, SINGLE)
    rng = random.Random(seed)
    orders = row["journal"]["orders"]
    require(len(orders) == n, "rounds")
    for order in orders:
        expected = list(arms)
        rng.shuffle(expected)
        require(order == expected, "timing order")
    timings = row["timings"]
    require(set(timings) == set(arms), "arms")
    times = {k: t["seconds"] for k, t in timings.items()}
    for k, t in times.items():
        require(len(t) == n and all(math.isfinite(x) and x > 0 for x in t), k)
        require(median(t) == timings[k]["median_seconds"], k)
        require(min(t) == timings[k]["min_seconds"], "minimum")
        require(float(np.percentile(t, 95)) == timings[k]["p95_seconds"], "p95")
        require(median(abs(x - median(t)) for x in t) == timings[k]["mad_seconds"], "MAD")
    a, b, c = (times[k] for k in ARMS)
    speedup, aa = median(a) / median(c), median(a) / median(b)
    require((speedup, aa) == (row["speedup"], row["aa_ratio"]), "median ratios")
    lo, hi = interval(a, c, seed)
    require(row["speedup_bootstrap_95_interval"] == [lo, hi], "paired interval")
    require(row["aa_bootstrap_95_interval"] == interval(a, b, seed), "control interval")
    stable = abs(aa - 1) <= 0.05
    require(row["aa_screen"] == ("passed" if stable else "failed"), "stability")
    verdict = "inconclusive"
    if stable and abs(speedup - 1) > max(0.05, 2 * abs(aa - 1)):
        if lo > 1 and speedup > 1:
            verdict = "faster"
        if hi < 1 and speedup < 1:
            verdict = "slower"
    require(verdict == row["performance_verdict"], "verdict")
    control = "—"
    if name == FRAME:
        alt = row["algorithm_controls"]["single_scipy"]
        t = times[SINGLE]
        require(alt["parity"] == PARITY and alt["timing_key"] == SINGLE, "control")
        require(alt["speedup_vs_astropy"] == median(a) / median(t), "control speed")
        require(alt["rastropy_speedup_vs_control"] == median(t) / median(c), "vs single")
        require(
            alt["rastropy_vs_control_bootstrap_95_interval"] == interval(t, c, seed), "control CI"
        )
        control = f"{1000 * median(t):,.2f}"
    peak = []
    for key in ("astropy", "rastropy"):
        obs = row["memory"][key]
        require(all(obs[k] == row[k] for k in KEYS), "memory identity")
        high = obs["peak_rss_mib"]
        require(math.isfinite(high) and high >= obs["setup_peak_rss_mib"] > 0, "memory")
        require(high - obs["setup_peak_rss_mib"] == obs["peak_growth_mib"], "growth")
        peak.append(high)
    label = f"Guide ({n} rounds)" if name == GUIDE else "LFC " + tier
    return (
        f"| {label} | {row['elements']:,} | {1000 * median(a):,.2f} | "
        f"{control} | {1000 * median(c):,.2f} | "
        f"{aa:.3f} | {speedup:.2f}× | {lo:.2f}–{hi:.2f} | "
        f"{peak[0]:.1f} / {peak[1]:.1f} | {verdict} |"
    )


def report(data):
    rows = data["records"]
    env = data["environment"]
    require(env["native_build"]["profile"] == "release" and len(env["affinity"]) == 1, "build")
    require(
        env["versions"]["astropy"] == "7.2.4" and env["versions"]["numpy"] == "2.5.5", "profile"
    )
    require([(r["case"], r["tier"], r["confirmation"]) for r in rows] == CASES, "matrix")
    require(rows[0]["gate"]["arrays"] == rows[1]["gate"]["arrays"], "guide replay")
    require(rows[0]["gate"]["flagged"] == rows[1]["gate"]["flagged"], "guide mask")
    require(rows[0]["inputs_sha256"] == rows[1]["inputs_sha256"], "guide input")
    require(len({row["inputs_sha256"] for row in rows[2:]}) == 1, "LFC input")
    guard = data["guard"]
    require(
        guard["case"] == FRAME and guard["tier"] == "extreme" and guard["status"] == "skipped",
        "guard",
    )
    require("exceeds one observed" in guard["reason"], "unsupported tier")
    table = [check_record(r, env) for r in rows]
    return "\n".join(
        (
            "# CCDProc reduction measurements",
            "",
            "Runtime columns show medians in milliseconds. Single uses one SciPy median.",
            "A/A is the first stock median divided by the second. The speed ratio divides",
            "the first by the scoped median. Peak process RSS is stock / scoped in MiB.",
            "The guide includes all 31 statements in each call. The LFC pipeline uses seven",
            "rounds at each size. See [method](README.md) and [paired samples](measurements.json).",
            "",
            "| Case | Pixels | Stock | Single | Scoped | A/A | Ratio | 95% CI | RSS | Verdict |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            *table,
            "",
        )
    )


def chart(data):
    plots = []
    for row in data["records"]:
        order = [*ARMS, SINGLE] if row["case"] == FRAME else ARMS
        plots.append(
            dict(
                tier=row["tier"],
                guide=row["case"] == GUIDE,
                rounds=row["repeats"],
                dims=row["fixture"]["shape"],
                flags=row["gate"]["flagged"],
                ratio=row["speedup"],
                interval=row["speedup_bootstrap_95_interval"],
                verdict=row["performance_verdict"],
                aa=row["aa_ratio"],
                times=[[1000 * t for t in row["timings"][k]["seconds"]] for k in order],
                rss=[row["memory"][k]["peak_rss_mib"] for k in ("astropy", "rastropy")],
            )
        )
    return json.dumps(plots, separators=(",", ":"), allow_nan=False)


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
