"""Export portable parity evidence and audit individual timing and memory observations."""

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import median

import numpy as np

ROOT = Path(__file__).parent
TIERS = {"medium": (256, 512, 1024), "large": (768, 1536, 8192), "super": (2304, 4608, 105783)}
GUIDE, GRID, IMAGE = "photutils_aperture", "gaussian_grid", "gaussian_catalog"
MATRIX = [(GUIDE, "medium"), *((k, t) for t in TIERS for k in (GRID, IMAGE))]
ARMS = ("astropy", "astropy_control", "rastropy")
CATALOG = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
GUIDE_DIGEST = "4a5627d896b641b515ea8ca28a7d8d0e474f49d15a0faa16d91dd11289fa8029"
BLOCKS = "030db5e455c5868392df67c426959089a1481b9734e98eaf10b310624506131e"
FIELDS = set(
    """png_80 png_200 pdf_200 svg_80 stdout data error bkg_mean aperture_area total_bkg
phot_bkgsub apersum_bkgsub plot_data background_median aperture_sum local_sum clip_min clip_max
table_id table_x_center table_y_center table_flux table_flux_err table_area table_flags
table_total_bkg table_flux_bkgsub state""".split()
)


def require(test, detail):
    if not test:
        raise ValueError(detail)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def artifacts(root, row):
    manifest = root / "manifest.json"
    pointer = row.pop("parity_artifacts")["primary"]
    sha = digest(manifest)
    require(sha == pointer["manifest_sha256"], manifest)
    obj = json.loads(manifest.read_bytes())
    require(obj["metadata"]["fixture"] == row["fixture"], manifest)
    require(len(obj["blobs"]) == pointer["blob_count"], manifest)
    for key, blob in obj["blobs"].items():
        file = root / "blobs" / (key + ".npy")
        require(blob["sha256"] == key == digest(file), file)
        require(file.stat().st_size == blob["bytes"] and blob["allow_pickle"] is False, file)
    outputs = obj["outputs"]
    require(outputs["astropy"] == outputs["rastropy"], manifest)
    observations = {}
    for arm, output in outputs.items():
        items = output["items"] if row["case"] == GUIDE else {"image": output}
        require({v["blob"] for v in items.values()} == set(obj["blobs"]), arm)
        observations[arm] = {k: v["blob"] for k, v in items.items()}
    return dict(manifest_sha256=sha, arrays=observations, storage_scope=obj["storage_scope"])


def journal(path, row):
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    require([e["sequence"] for e in events] == list(range(len(events))), path)
    require(events[-1]["event"] == "worker_completed", path)
    ends = [e for e in events if e["event"] == "sample_end"]
    orders = [e["order"] for e in events if e["event"] == "round_end"]
    require(len(ends) == 21 and len(orders) == 7, path)
    for i, e in enumerate(ends):
        r, j = divmod(i, 3)
        require((e["round"], e["position"], e["backend"]) == (r, j, orders[r][j]), path)
        require(e["seconds"] == row["timings"][e["backend"]]["seconds"][r], path)
    return dict(sha256=digest(path), orders=orders)


def extract(root):
    data = dict(files={}, records=[])
    for case, tier in MATRIX + [("guards", "")]:
        filename = f"{case}-{tier}.json" if tier else "guards.json"
        path = root / "results" / filename
        source = json.loads(path.read_bytes())
        m = source["metadata"]
        require(m["git_dirty"] is False and len(m["affinity"]) == 1, path)
        data["files"][filename] = digest(path)
        if not tier:
            require(m["git_commit"] == data["environment"]["git_commit"], path)
            data["guards"] = [
                {k: r[k] for k in ("case", "tier", "status", "reason")} for r in source["results"]
            ]
            continue
        common = {
            k: m[k]
            for k in (
                "git_commit",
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
                "lock_sha256",
            )
        }
        require(data.setdefault("environment", common) == common, path)
        (row,) = source["results"]
        require((row["case"], row["tier"]) == (case, tier), path)
        row["comparison"] = artifacts(root / "outputs" / case / tier / "primary", row)
        row["journal"] = journal(root / "events" / case / tier / "timing/events.jsonl", row)
        for k in (
            "events_path",
            "events_dir",
            "event_journals",
            "parity_artifacts_dir",
            "ztf_batch_objects",
        ):
            del row[k]
        for obs in row["memory"].values():
            del obs["events_path"], obs["ztf_batch_objects"]
        data["records"].append(row)
    return data


def interval(a, b, seed):
    paired = np.random.default_rng(seed).integers(0, 7, (2000, 7))
    ratios = np.median(np.asarray(a)[paired], axis=1) / np.median(np.asarray(b)[paired], axis=1)
    return np.percentile(ratios, [2.5, 97.5]).tolist()


def check_record(record, env):
    case, tier = record["case"], record["tier"]
    key = f"{case} {tier}"
    ny, nx, n = TIERS[tier]
    recipe = record["fixture"]
    if case == GUIDE:
        ny, nx = 300, 500
        require(
            recipe["guide_sha256"] == GUIDE_DIGEST and recipe["selected_code_sha256"] == BLOCKS, key
        )
        require(recipe["blocks"] == 35 and recipe["clock"] == "fixed UTC 2000-01-01", key)
        require(recipe["renders"] == [["png", 80], ["png", 200], ["pdf", 200], ["svg", 80]], key)
    elif case == IMAGE:
        require(
            recipe["archive_sha256"] == CATALOG and recipe["selection"] == "file-order prefix", key
        )
        require(recipe["sources"] == n and recipe["weight"] == "unit peak", key)
        require(recipe["sigma_pixels"] == 1.1 and recipe["bbox_factor"] == 4.0, key)
    require(recipe["observations"] is (case == IMAGE), key)
    require(recipe["image_shape"] == [ny, nx] and record["elements"] == ny * nx, key)
    require(recipe["scope_inside_clock"] and recipe["project_votes"] == 0, key)
    require(record["status"] == "passed" and record["backend"] == "rust", key)
    require(
        record["parity"] == dict(status="passed_on_benchmark_input", rtol=0, atol=0, warnings=[]),
        key,
    )
    cmp = record["comparison"]["arrays"]
    require(cmp["astropy"] == cmp["rastropy"], key)
    require(set(cmp["astropy"]) == (FIELDS if case == GUIDE else {"image"}), key)
    require(all(len(bytes.fromhex(v)) == 32 for v in cmp["astropy"].values()), key)
    operation = (
        "modeling.Gaussian2D.evaluate" if case == GRID else "photutils.datasets.make_model_image"
    )
    (event,) = record["dispatch"]
    require(event["operation"] == operation and event["backend"] == "rust", key)
    require(event["calls"] == (2 if case == GUIDE else 1) and not record["forwarded_astropy"], key)
    for name in ("runtime_sha256", "source_sha256"):
        require(record[name] == env[name], key)
    peak = []
    for arm in ("astropy", "rastropy"):
        obs = record["memory"][arm]
        for name in ("runtime_sha256", "source_sha256", "inputs_sha256"):
            require(obs[name] == record[name], key)
        value = obs["peak_rss_mib"]
        require(math.isfinite(value) and value >= obs["setup_peak_rss_mib"] > 0, key)
        require(obs["peak_growth_mib"] == value - obs["setup_peak_rss_mib"], key)
        peak.append(value)
    orders = record["journal"]["orders"]
    require(len(orders) == 7, key)
    rng = random.Random(env["seed"])
    for order in orders:
        expected = list(ARMS)
        rng.shuffle(expected)
        require(order == expected, key)
    timings = record["timings"]
    require(set(timings) == set(ARMS), key)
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
    return (
        f"| `{case}` | {tier} | {ny * nx:,} | {median(a) * 1000:.2f} | "
        f"{median(c) * 1000:.2f} | {aa:.3f} | {speedup:.2f}× | "
        f"{lo:.2f}–{hi:.2f} | {peak[0]:.1f} / {peak[1]:.1f} | {verdict} |"
    )


def report(data):
    env = data["environment"]
    require([(r["case"], r["tier"]) for r in data["records"]] == MATRIX, "incomplete matrix")
    require((env["repeats"], env["seed"], env["warmups"]) == (7, 20261206, 1), "protocol")
    require(env["native_build"]["profile"] == "release" and len(env["affinity"]) == 1, "runtime")
    require(env["versions"]["astropy"] == "7.2.4" and env["versions"]["numpy"] == "2.5.5", "pin")
    guards = data["guards"]
    require(len(guards) == 2 and {g["case"] for g in guards} == {GRID, IMAGE}, "missing guard")
    require(all(g["status"] == "skipped" and g["tier"] == "extreme" for g in guards), "guard")
    rows = [check_record(r, env) for r in data["records"]]
    return "\n".join(
        (
            "# Gaussian models and aperture photometry",
            "",
            "Times are medians in milliseconds. A/A divides the two stock Astropy medians.",
            "The ratio divides the first by the accelerated median. The interval resamples",
            "seven paired rounds. Peak process RSS in MiB is shown as stock / accelerated.",
            "See [method and scope](README.md) and [individual rounds](measurements.json).",
            "",
            "| Case | Tier | Pixels | Stock | Scope | A/A | Ratio | 95% CI | Peak RSS | Verdict |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
            *rows,
            "",
        )
    )


def chart(data):
    values = []
    for r in data["records"]:
        times = r["timings"]
        order = ARMS
        samples = [[1000 * x for x in times[k]["seconds"]] for k in order if k in times]
        values.append(
            dict(
                case=r["case"],
                tier=r["tier"],
                n=r["fixture"].get("sources", r["elements"]),
                peak=[r["memory"][k]["peak_rss_mib"] for k in ("astropy", "rastropy")],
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
