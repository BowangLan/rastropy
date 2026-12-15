"""Extract evidence locally. Recompute all published ratios without the raw spectra."""

import argparse
import hashlib
import io
import json
import math
import random
from pathlib import Path
from statistics import median

import numpy as np

ROOT = Path(__file__).parent
GUIDE = "specutils_quickstart"
JAC = "solar_jacobian"
FIT = "solar_continuum"
SIZES = {"medium": 32768, "large": 262144, "super": 4057462}
CASES = [(GUIDE, "medium"), *((c, t) for t in SIZES for c in (JAC, FIT))]
ARMS = ("astropy", "astropy_control", "rastropy", "control:numpy")
IDENTITY = ("source_sha256", "runtime_sha256", "inputs_sha256")
SEED = 20261215
MANUAL = "de9b265529223f006983d32dc57444ee2d783aea109ae5d9debaa7eb996e62a0"
SLICE = "f810f54d623dede8bcb5ae7161486eb845d06a6952e0abf712954c5b483061db"
UNITS = "8b255a64bb552825c38a93d8a744020ef09aadd1215f9bcefd473420827fba6f"
SDSS = "6956775a6d003ffe13c9dd75d5e961209720b4ca7af057b8c9fb4a391337212c"
ATLAS = "982f72b71d2f48c657cb799d1058cc12a9735b0d9141e44a2084ca6f1a17b88b"
GATE = dict(status="passed_on_benchmark_input", rtol=0, atol=0, warnings=[])


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def serialized(array):
    buf = io.BytesIO()
    np.save(buf, array, allow_pickle=False)
    return hashlib.sha256(buf.getbuffer()).hexdigest()


def read_gate(folder, pointer, row, role):
    path = folder / "manifest.json"
    require(sha(path) == pointer["manifest_sha256"], path)
    manifest = json.loads(path.read_bytes())
    m = manifest["metadata"]
    require(
        all(m[k] == row[k] for k in ("case", "tier", "elements", "fixture", "seed", *IDENTITY)),
        path,
    )
    require(m["warnings"] == {"astropy": [], role: []}, path)
    require(m["rtol"] == m["atol"] == 0, path)
    require(m.get("control_label") == ("numpy" if role == "control" else None), path)
    outputs = manifest["outputs"]
    require(outputs["astropy"] == outputs[role], path)
    require(len(manifest["blobs"]) == pointer["blob_count"], path)
    for digest, b in manifest["blobs"].items():
        blob = folder / "blobs" / (digest + ".npy")
        require(sha(blob) == b["sha256"] == digest, blob)
        require(blob.stat().st_size == b["bytes"] and b["allow_pickle"] is False, blob)
    arrays = {}
    for backend, out in outputs.items():
        items = {"jac": out} if row["case"] == JAC else out["items"]
        arrays[backend] = {name: item["blob"] for name, item in items.items()}
    require(set(arrays["astropy"].values()) == set(manifest["blobs"]), path)
    record = dict(manifest_sha256=sha(path), arrays=arrays)

    def values(label):
        digest = arrays["astropy"][label]
        return np.load(folder / "blobs" / (digest + ".npy"), allow_pickle=False, mmap_mode="r")

    if row["case"] == JAC:
        require(values("jac").shape == (row["elements"], 32), path)
    elif role == "rastropy":
        record["state"] = json.loads(values("state").tobytes())
        if row["case"] == GUIDE:
            for label in ("normalized.png", "raw.png"):
                require(values(label)[:8].tobytes() == b"\x89PNG\r\n\x1a\n", label)
            require(values("stdout").size == values("stderr").size == 0, path)
            record["ew"] = values("equivalent_width").view("<f8").item()
        else:
            record["coefficients"] = values("coefficients").view("<f8").tolist()
    return record


def journal(path, row):
    log = [json.loads(line) for line in path.read_bytes().splitlines()]
    require([e["sequence"] for e in log] == list(range(len(log))), path)
    require(log[-1]["event"] == "worker_completed", path)
    orders = [e["order"] for e in log if e["event"] == "round_end"]
    samples = [e for e in log if e["event"] == "sample_end"]
    require(len(samples) == 4 * len(orders) == 4 * row["repeats"], path)
    for i, e in enumerate(samples):
        r, j = divmod(i, 4)
        require((e["round"], e["position"], e["backend"]) == (r, j, orders[r][j]), path)
        require(row["timings"][e["backend"]]["seconds"][r] == e["seconds"], path)
    return dict(sha256=sha(path), orders=orders)


def extract_case(directory, case, tier):
    path = directory / "results" / f"{case}-{tier}.json"
    doc = json.loads(path.read_bytes())
    m = doc["metadata"]
    require(m["git_dirty"] is False, path)
    env = {
        k: m[k]
        for k in (
            "git_commit",
            "source_sha256",
            "runtime_sha256",
            "native_binary_sha256",
            "native_build",
            "rustc",
            "lock_sha256",
            "python",
            "platform",
            "versions",
            "uv",
            "thread_environment",
            "affinity",
            "total_memory_mib",
        )
    }
    (row,) = doc["results"]
    require(row["case"] == case and row["tier"] == tier and row["status"] == "passed", path)
    sources = {k: v["sha256"] for k, v in m["sources"].items()}
    row.update(
        original_sha256=sha(path),
        sources=sources,
        **{k: m[k] for k in ("repeats", "warmups", "seed")},
    )
    folder = directory / "outputs" / case / tier
    receipts = row.pop("parity_artifacts")
    row["gate"] = read_gate(folder / "primary", receipts["primary"], row, "rastropy")
    row["numpy_gate"] = read_gate(
        folder / "control-0000", receipts["controls"]["numpy"], row, "control"
    )
    row["journal"] = journal(directory / "events" / case / tier / "timing/events.jsonl", row)
    for k in (
        "events_path",
        "event_journals",
        "events_dir",
        "ztf_batch_objects",
        "parity_artifacts_dir",
    ):
        del row[k]
    for sample in row["memory"].values():
        del sample["events_path"], sample["ztf_batch_objects"]
    return env, row


def extract(directory):
    data = dict(records=[])
    for case, tier in CASES:
        env, row = extract_case(directory, case, tier)
        require(data.setdefault("environment", env) == env, "mixed builds")
        data["records"].append(row)
    path = directory / "results/guards.json"
    g = json.loads(path.read_bytes())
    require(
        not g["metadata"]["git_dirty"] and g["metadata"]["git_commit"] == env["git_commit"], path
    )
    data["guards"] = g["results"]
    data["guards_sha256"] = sha(path)
    return data


def check_gate(row):
    case = row["case"]
    f = row["fixture"]
    g = row["gate"]
    keys = g["arrays"]["astropy"]
    control = row["numpy_gate"]["arrays"]
    require(
        keys == g["arrays"]["rastropy"] == control["control"] == control["astropy"], "observations"
    )
    require(all(len(bytes.fromhex(v)) == 32 for v in keys.values()), "observation digest")
    require(row["parity"] == row["algorithm_controls"]["numpy"]["parity"] == GATE, "parity")
    require(f["degree"] == 3 and f["scope_inside_clock"] and f["project_votes"] == 0, "fixture")
    require(row["backends"] == ["rust"] and not row["forwarded_astropy"], "routing")
    n = row["elements"]
    if case != JAC:
        state = g["state"]
        raw = json.dumps(state, allow_nan=False).encode()
        require(serialized(np.frombuffer(raw, dtype="u1")) == keys["state"], "serialized state")
    if case == GUIDE:
        require(row["sources"] == dict(specutils_guide=MANUAL, sdss_spectrum=SDSS), "guide files")
        require(
            (f["guide_sha256"], f["slice_sha256"], f["code_sha256"], f["spectrum_sha256"])
            == (MANUAL, SLICE, UNITS, SDSS),
            "guide selection",
        )
        require(
            n == 3827 and f["specutils"] == "2.5.0" and f["matplotlib"] == "3.11.2", "guide profile"
        )
        require(f["units"] == len(state["steps"]) == 24 and f["plots"] == 2, "guide units")
        required = {
            "state",
            "raw.png",
            "normalized.png",
            "lamb",
            "flux",
            "stdout",
            "stderr",
            "equivalent_width",
            "spec.flux",
            "spec.spectral_axis",
            "cont_norm_spec.flux",
            "cont_norm_spec.spectral_axis",
        }
        require(
            set(keys) == required and keys["raw.png"] != keys["normalized.png"], "guide outputs"
        )
        require(
            state["equivalent_width"][2] == "Angstrom" and round(g["ew"], 8) == -14.82013888,
            "H-alpha",
        )
        require(
            serialized(np.array([g["ew"]], "<f8").view("u1")) == keys["equivalent_width"], "EW hash"
        )
        calls = 5
    else:
        require(row["sources"] == dict(solar_atlas=ATLAS) and f["atlas_sha256"] == ATLAS, "atlas")
        require(n == SIZES[row["tier"]] and f["start"] == (SIZES["super"] - n) // 2, "crop")
        if case == FIT:
            require(
                set(keys)
                == {
                    "fun",
                    "jac",
                    "grad",
                    "cost",
                    "optimality",
                    "param_cov",
                    "active_mask",
                    "coefficients",
                    "residual",
                    "state",
                },
                "fit products",
            )
            require(state["jac"][4] == [n, 4] and state["residual"][4] == [n], "fit shape")
            require(
                state["warnings"]
                == [
                    [
                        "AstropyUserWarning",
                        "Model is linear in parameters; consider using linear fitting methods.",
                    ]
                ],
                "warning",
            )
            calls = state["solver"][1]
            require(calls > 0 and state["solver"][2] > 0, "solver")
            require(
                serialized(np.array(g["coefficients"], "<f8").view("u1")) == keys["coefficients"],
                "coefficients",
            )
        else:
            require(case == JAC and set(keys) == {"jac"}, "Jacobian")
            calls = 1
    require(
        row["dispatch"]
        == [
            dict(
                operation="modeling.polynomial_fit",
                backend="rust",
                reason="polynomial Jacobian",
                calls=calls,
            )
        ],
        "dispatch",
    )


def interval(a, b):
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(a), (2000, len(a)))
    x = np.median(np.asarray(a)[idx], axis=1)
    y = np.median(np.asarray(b)[idx], axis=1)
    return np.percentile(x / y, [2.5, 97.5]).tolist()


def check(row, env):
    check_gate(row)
    n, warm = (21, 2) if row["case"] == GUIDE else (7, 1)
    require(
        row["status"] == "passed"
        and (row["repeats"], row["warmups"], row["seed"]) == (n, warm, SEED),
        "protocol",
    )
    require(all(row[k] == env[k] for k in IDENTITY[:2]), "runtime")
    rng = random.Random(SEED)
    orders = row["journal"]["orders"]
    require(len(orders) == n, "rounds")
    for order in orders:
        arms = list(ARMS)
        rng.shuffle(arms)
        require(order == arms, "arm order")
    times = row["timings"]
    require(set(times) == set(ARMS), "timing arms")
    for t in times.values():
        s = t["seconds"]
        require(len(s) == n and all(math.isfinite(v) and v > 0 for v in s), "samples")
        require(median(s) == t["median_seconds"] and min(s) == t["min_seconds"], "summaries")
        require(float(np.percentile(s, 95)) == t["p95_seconds"], "p95")
        require(median(abs(x - median(s)) for x in s) == t["mad_seconds"], "MAD")
    a, b, c, d = (times[k]["seconds"] for k in ARMS)
    aa = median(a) / median(b)
    ratio = median(a) / median(c)
    require((aa, ratio) == (row["aa_ratio"], row["speedup"]), "ratios")
    require(interval(a, b) == row["aa_bootstrap_95_interval"], "A/A interval")
    lo, hi = interval(a, c)
    require([lo, hi] == row["speedup_bootstrap_95_interval"], "interval")
    stable = abs(aa - 1) <= 0.05
    require(row["aa_screen"] == ("passed" if stable else "failed"), "stability")
    verdict = "inconclusive"
    if stable and abs(ratio - 1) > max(0.05, 2 * abs(aa - 1)):
        if lo > 1 and ratio > 1:
            verdict = "faster"
        elif hi < 1 and ratio < 1:
            verdict = "slower"
    require(row["performance_verdict"] == verdict, "verdict")
    ctl = row["algorithm_controls"]["numpy"]
    require(
        ctl["timing_key"] == ARMS[3] and ctl["speedup_vs_astropy"] == median(a) / median(d),
        "control",
    )
    require(ctl["rastropy_speedup_vs_control"] == median(d) / median(c), "NumPy ratio")
    require(interval(d, c) == ctl["rastropy_vs_control_bootstrap_95_interval"], "NumPy interval")
    peaks = []
    for backend in ("astropy", "rastropy"):
        m = row["memory"][backend]
        require(all(m[k] == row[k] for k in IDENTITY), "memory run")
        peak = m["peak_rss_mib"]
        require(
            peak >= m["setup_peak_rss_mib"] > 0
            and peak - m["setup_peak_rss_mib"] == m["peak_growth_mib"],
            "RSS",
        )
        peaks.append(peak)
    name = (
        "Guide"
        if row["case"] == GUIDE
        else ("Fit" if row["case"] == FIT else "Jacobian") + " " + row["tier"]
    )
    return (
        f"| {name} | {row['elements']:,} | {1000 * median(a):,.2f} | {1000 * median(d):,.2f} | "
        f"{1000 * median(c):,.2f} | {aa:.3f} | {ratio:.2f}× | {lo:.2f}–{hi:.2f} | "
        f"{peaks[0]:.1f} / {peaks[1]:.1f} | {verdict} |"
    )


def report(data):
    env = data["environment"]
    require(env["native_build"]["profile"] == "release" and len(env["affinity"]) == 1, "build")
    require(
        env["versions"]["astropy"] == "7.2.4" and env["versions"]["numpy"] == "2.5.5", "versions"
    )
    rows = data["records"]
    require([(r["case"], r["tier"]) for r in rows] == CASES, "matrix")
    for j, f in zip(rows[1::2], rows[2::2], strict=True):
        require(
            j["fixture"] == f["fixture"] and j["inputs_sha256"] == f["inputs_sha256"],
            "paired crops",
        )
    require(
        [(r["case"], r["tier"]) for r in data["guards"]] == [(JAC, "extreme"), (FIT, "extreme")],
        "guards",
    )
    for g in data["guards"]:
        require(g["status"] == "skipped" and "exceeds the observed solar" in g["reason"], "guard")
    table = [check(r, env) for r in rows]
    return "\n".join(
        [
            "# Specutils and solar spectroscopy measurements",
            "",
            "Times are median milliseconds. A/A compares two stock Astropy runs.",
            "The ratio divides stock by scoped time. Peak RSS is stock / scoped in MiB.",
            "The 21-round guide includes two PNG renders. Each seven-round solar fit",
            "already includes Jacobian construction. The isolated Jacobian is a diagnostic.",
            "See the [method](README.md) and [samples](measurements.json).",
            "",
            "| Case | Samples | Stock | NumPy | Scoped | A/A | Ratio | 95% CI | RSS | Verdict |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            *table,
            "",
        ]
    )


def verify_initial(first, final):
    """Check the original incomplete series without pooling its timings."""
    fail = first["failure"]
    require((fail["case"], fail["tier"], fail["status"]) == (JAC, "super", "failed"), "initial")
    require(fail["reason"] == "incomplete polynomial dispatch", "initial error")
    require(fail["phase"] == "gate_start" and fail["timed_rounds"] == 0, "initial timing")
    require(fail["index"] == 2024708 and fail["min_nonzero"] == 1e-8, "initial limit")
    require(1e-16 < float.fromhex(fail["x_hex"]) < 1e-8, "small coordinate")
    require(
        first["environment"]["git_commit"] == "2c00849da0476caa443a6bc1ad8488718b810fe3",
        "first commit",
    )
    require(len(first["records"]) == 5, "initial series")
    for old, new in zip(first["records"], final["records"][:5], strict=True):
        check(old, first["environment"])
        require(all(old[k] == new[k] for k in ("case", "tier", "fixture")), "matched inputs")
        require(old["gate"]["arrays"] == new["gate"]["arrays"], "unchanged observations")


def verify_interruption(partial, final):
    """Keep the interrupted measurement independent of the reported timings."""
    full = next(r for r in final["records"] if (r["case"], r["tier"]) == (JAC, "super"))
    require(
        (partial["exit_code"], partial["memory_arm"], partial["last_event"])
        == (143, "astropy", "fixture_start"),
        "interrupted memory worker",
    )
    for k in ("case", "tier", "seed", "warmups", "repeats", *IDENTITY):
        require(partial[k] == full[k], "interrupted inputs")
    for role, gate in (("rastropy", "gate"), ("control", "numpy_gate")):
        require(partial[role]["arrays"] == full[gate]["arrays"], "interrupted observations")
    require(partial["journal"]["orders"] == full["journal"]["orders"], "interrupted order")
    require(partial["journal"]["sha256"] != full["journal"]["sha256"], "reused journal")
    for key in ARMS:
        samples = partial["timings"][key]["seconds"]
        require(
            len(samples) == full["repeats"] and all(math.isfinite(s) and s > 0 for s in samples),
            "interrupted timings",
        )
        require(samples != full["timings"][key]["seconds"], "reused timings")


def chart(data):
    plots = []
    for r in data["records"]:
        plots.append(
            dict(
                case=r["case"],
                tier=r["tier"],
                n=r["elements"],
                ratio=r["speedup"],
                ci=r["speedup_bootstrap_95_interval"],
                aa=r["aa_ratio"],
                verdict=r["performance_verdict"],
                times=[[1000 * x for x in r["timings"][k]["seconds"]] for k in ARMS],
                rss=[r["memory"][k]["peak_rss_mib"] for k in ARMS[::2]],
            )
        )
    return json.dumps(plots, separators=(",", ":"), allow_nan=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", type=Path)
    args = parser.parse_args()
    archive = ROOT / "measurements.json"
    results = ROOT / "REPORT.md"
    page = ROOT / "results.html"
    before, rest = page.read_text().split('id="samples">')
    old, after = rest.split("</script>", 1)
    data = extract(args.extract) if args.extract else json.loads(archive.read_bytes())
    table = report(data)
    if args.extract:
        archive.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        results.write_text(table)
        page.write_text(before + 'id="samples">' + chart(data) + "</script>" + after)
    else:
        require(old == chart(data) and results.read_text() == table, "stale presentation")
        previous = ROOT / "first-attempt.json"
        if previous.exists():
            verify_initial(json.loads(previous.read_bytes()), data)
            verify_interruption(json.loads((ROOT / "interrupted.json").read_bytes()), data)
    print(table)


if __name__ == "__main__":
    main()
