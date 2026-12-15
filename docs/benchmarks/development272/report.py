"""Check the raw scientific records or audit all archived timing decisions."""

import argparse
import hashlib
import json
import random
import runpy
from pathlib import Path

import numpy as np

from benchmarks import transit_survey as survey

HERE = Path(__file__).resolve().parent
K = HERE.parent / "development215/notebook"
SEED = 20261218
ROLES = ("reference", "control", "candidate")
CELLS = (4, 8, 10, 11, 15, 17, 19, 23, 25, 27, 29, 32, 34, 36, 38, 39, 45)
CURRENT = "98ebff31e550cb2ac295daf094e69e3e2e4a2a63a51ce40107ce079a3c98fa25"
PREVIOUS = "01c8496fd9fb160bdca7ed406018ddd5357bc3e7f554c59513d35175b936858c"


def read(path):
    return json.loads(path.read_bytes())


def validate(condition, message):
    if not condition:
        raise ValueError(message)


def hex_digest(value):
    return isinstance(value, str) and len(value) == 64 and not set(value) - set("0123456789abcdef")


def signature(path):
    """Only execution clocks are omitted from each per-cell observation."""
    h = hashlib.sha256()
    for cell in CELLS:
        stem = path / f"cell-{cell:02}"
        record = read(stem.with_suffix(".json"))
        record.pop("clocks")
        h.update(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
        for suffix in ("-started.json", "-display.json", ".stdout", ".stderr"):
            h.update(survey.digest(stem.with_name(stem.name + suffix)).encode())
    return h.hexdigest()


def capture_notebook(folder):
    check = runpy.run_path(str(K / "check_saved.py"))["compare"]
    plan = read(folder / "plan.json")
    validate(plan["threads"] == 1 and len(plan["affinity"]) == 1, "thread count")
    summary = dict(
        seed=plan["seed"],
        cpu=plan["affinity"][0],
        scripts=plan["source"],
        wheel=plan["wheel"]["sha256"],
        lock=plan["profile"]["sha256"],
        products=survey.digest(K / "data.json"),
        rounds=[],
    )
    for entry in plan["schedule"]:
        root = folder / f"round-{entry['index']:03d}"
        group = read(root / "completed.json")
        validate({k: group[k] for k in entry} == entry, "changed launch order")
        samples = group["samples"]
        for role in entry["order"]:
            sample = samples[role]
            obs = root / role / "observations"
            validate(sample == read(root / f"{role}.json"), "changed timing summary")
            validate(
                sample["elapsed_ns"] == read(root / role / "terminal.json")["elapsed_ns"],
                "process clock",
            )
            for cell, clock in sample["cell_wall_ns"].items():
                validate(read(obs / f"{cell}.json")["clocks"]["wall_ns"] == clock, "cell clock")
            sample["observation"] = signature(obs)
            result = read(obs / "result.json")
            sample["frontend"] = {
                key: result["frontend"][key]
                for key in ("IPython", "matplotlib", "lightkurve", "numpy", "astropy")
            }
            validate(result["offline_policy"] == read(K / "data.json"), "product hashes")
            if role == "candidate":
                sample.update(
                    native=result["native"]["sha256"],
                    transit=result["candidate_dispatch"],
                    workers=result["last_transit_workers"],
                    clip=result["clipping"],
                    index=result["indices"]["counts"]["accepted"],
                    means=result["binning"]["reduction_counts_delta"]["default_mean_accepted"],
                )
        group["checks"] = {}
        for reference in ROLES[:2]:
            roles = [reference, "candidate"]
            comparison = check(
                [root / name for name in roles],
                [samples[name]["terminal_sha256"] for name in roles],
                portable=True,
            )
            validate(
                read(root / f"comparison-{reference}.json") == comparison, "changed comparison"
            )
            group["checks"][reference] = {
                k: comparison[k]
                for k in (
                    "terminal_sha256",
                    "selected_observations_match",
                    "different_observations",
                    "numeric_array_references_per_role",
                    "object_array_references_per_role",
                    "unique_numeric_blobs",
                    "inline_pngs_reference",
                    "full_state_proven",
                    "speed_qualified",
                )
            }
        summary["rounds"].append(group)
    return summary


def collect(root):
    data = {}
    if (root / "notebook").is_dir():
        data["notebook"] = capture_notebook(root / "notebook")
    if (root / "survey").is_dir():
        folder = root / "survey"
        plan = read(folder / "plan.json")
        series = {}
        for tier in plan["tiers"]:
            lines = (folder / f"{tier}.jsonl").read_text().splitlines()
            series[tier] = [json.loads(line) for line in lines]
        data["survey"] = dict(plan=plan, series=series, memory=read(folder / "memory.json"))
    return data


def audit_notebook(note):
    validate(note["seed"] == SEED and len(note["rounds"]) == 6, "incomplete rounds")
    validate(
        note["scripts"] == {f.name: survey.digest(f) for f in K.glob("*.py")}
        and note["products"] == survey.digest(K / "data.json")
        and note["lock"] == survey.digest(K / "uv.lock")
        and hex_digest(note["wheel"]),
        "notebook sources",
    )
    rng = random.Random(SEED)
    terminals = set()
    for index, group in enumerate(note["rounds"]):
        order = list(ROLES)
        rng.shuffle(order)
        samples = group["samples"]
        validate(
            group["index"] == index
            and group["warmup"] is (index == 0)
            and group["order"] == order
            and list(samples) == order,
            "unpaired jobs",
        )
        for sample in samples.values():
            clocks = sample["cell_wall_ns"]
            validate(
                list(clocks) == [f"cell-{c:02}" for c in CELLS] and min(clocks.values()) > 0,
                "cell order",
            )
            validate(
                sample["elapsed_ns"] >= sample["summed_cell_ns"] == sum(clocks.values())
                and sample["search_cell_ns"] == clocks["cell-15"] + clocks["cell-32"],
                "clock mismatch",
            )
            validate(
                hex_digest(sample["terminal_sha256"])
                and sample["terminal_sha256"] not in terminals,
                "duplicate process",
            )
            terminals.add(sample["terminal_sha256"])
            validate(
                hex_digest(sample["observation"])
                and sample["observation"] == samples["reference"]["observation"]
                and sample["frontend"] == samples["reference"]["frontend"],
                "changed observation",
            )
        candidate = samples["candidate"]
        validate(
            candidate["transit"] == dict(accepted=2, declined=0, restored=True)
            and candidate["workers"] == 1
            and candidate["clip"] == dict(accepted=1, declined=0, restored=True)
            and candidate["index"] == candidate["means"] == 21
            and hex_digest(candidate["native"])
            and candidate["native"] == note["rounds"][0]["samples"]["candidate"]["native"],
            "wrong dispatch",
        )
        for role in ROLES[:2]:
            validate(
                group["checks"][role]
                == dict(
                    terminal_sha256=[
                        samples[role]["terminal_sha256"],
                        candidate["terminal_sha256"],
                    ],
                    selected_observations_match=True,
                    different_observations=[],
                    numeric_array_references_per_role=15836,
                    object_array_references_per_role=17,
                    unique_numeric_blobs=[539, 539],
                    inline_pngs_reference=9,
                    full_state_proven=False,
                    speed_qualified=False,
                ),
                "comparison mismatch",
            )


def audit(data, published=False):
    validate(bool(data) and set(data) <= {"notebook", "survey"}, "missing experiment")
    if published:
        validate(set(data) == {"notebook", "survey"}, "missing series")
        validate(
            data["notebook"]["rounds"][0]["samples"]["candidate"]["native"] == CURRENT,
            "native checksum",
        )
    if "notebook" in data:
        audit_notebook(data["notebook"])
    if "survey" not in data:
        return
    experiment = data["survey"]
    plan = experiment["plan"]
    native = plan["native"]
    validate(
        plan["driver"] == survey.digest(survey.__file__)
        and plan["data"] == survey.PINNED_REFERENCE["sha256"]
        and plan["seed"] == survey.SEED,
        "survey inputs",
    )
    validate(
        plan["tiers"]
        and plan["tiers"] == list(experiment["series"])
        and set(plan["tiers"]) <= set(survey.TIERS),
        "survey tiers",
    )
    if published:
        validate(
            plan["tiers"] == list(survey.TIERS)
            and native == dict(current=CURRENT, previous=PREVIOUS),
            "release versions",
        )
    validate(
        set(native) == {"previous", "current"}
        and all(hex_digest(x) for x in native.values())
        and len(set(native.values())) == 2,
        "native builds",
    )
    stars = plan["stars"]
    validate(list(experiment["memory"]) == plan["tiers"], "missing memory runs")
    validate(
        len(stars) == len(set(key for key, _ in stars)) == 32 and min(n for _, n in stars) >= 64,
        "object selection",
    )
    for tier, rows in experiment["series"].items():
        validate(
            [(r["index"], r["arm"]) for r in rows] == list(survey.schedule(tier)),
            "incomplete survey",
        )
        ref = rows[0]
        validate(
            hex_digest(ref["input"]) and hex_digest(ref["output"]["sha256"]), "missing data hashes"
        )
        for row in rows:
            survey.check_row(row, ref, tier, row["arm"], native)
        memory = experiment["memory"][tier]
        validate(list(memory) == list(survey.ARMS), "missing memory arm")
        for arm, sample in memory.items():
            expected = next(row for row in rows if row["arm"] == arm)
            for key in ("input", "output", "warnings", "versions", "native", "calls"):
                validate(sample[key] == expected[key], "memory worker drift")
            validate(sample["peak_kib"] >= sample["resident_kib"] > 0, "worker memory")
            validate("elapsed_ns" not in sample and "cpu_ns" not in sample, "extra timing")
        for (key, k, n), (source, total) in zip(
            ref["output"]["peaks"], stars[: survey.TIERS[tier]], strict=True
        ):
            validate(source == key and 0 <= k < survey.TRIALS and 0 <= n <= total, "selected peak")


def paired(a, b, seed):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    validate(
        len(a) == len(b)
        and len(a) >= 5
        and np.all(np.isfinite([a, b]))
        and np.all(a > 0)
        and np.all(b > 0),
        "invalid clock",
    )
    indices = np.random.default_rng(seed).integers(0, len(a), size=(10000, len(a)))
    ratios = np.median(a[indices], axis=1) / np.median(b[indices], axis=1)
    lo, hi = np.percentile(ratios, [2.5, 97.5])
    return [float(np.median(a) / np.median(b)), float(lo), float(hi)]


def comparisons(data):
    rows = []

    def add(name, arms, columns, seed, diagnostic, rss=None):
        for i, (a, b) in enumerate(zip([0, 0, 0, 2], [1, 2, 3, 3])):
            if b >= len(columns):
                continue
            left, right = columns[a], columns[b]
            ratio, lo, hi = paired(left, right, seed)
            if i == 0:
                stable = lo >= 0.95 and hi <= 1.05
                status = "stable" if stable else "unstable"
            elif not stable:
                status = "inconclusive"
            elif diagnostic:
                status = "diagnostic"
            elif ratio > 1.05 and lo > 1:
                status = "faster"
            else:
                status = "no gain established"
            rows.append(
                dict(
                    name=name,
                    base=arms[a],
                    arm=arms[b],
                    a=left,
                    b=right,
                    rss=None if rss is None else rss[b],
                    ratio=ratio,
                    lo=lo,
                    hi=hi,
                    status=status,
                )
            )

    if "notebook" in data:
        for name, key in [
            ("Notebook", "elapsed_ns"),
            ("All cells", "summed_cell_ns"),
            ("Search cells", "search_cell_ns"),
        ]:
            add(
                name,
                ROLES,
                [
                    [r["samples"][role][key] for r in data["notebook"]["rounds"][1:]]
                    for role in ROLES
                ],
                SEED,
                True,
            )
    if "survey" in data:
        for tier, rows_ in data["survey"]["series"].items():
            groups = [
                [r for r in rows_ if r["arm"] == arm and r["index"] > 0] for arm in survey.ARMS
            ]
            add(
                tier,
                survey.ARMS,
                [[r["elapsed_ns"] for r in g] for g in groups],
                survey.SEED,
                False,
                [data["survey"]["memory"][tier][a]["peak_kib"] / 1024 for a in survey.ARMS],
            )
    return rows


def search_limits(note):
    """Hold all work outside the two search cells fixed in each stock run."""
    samples = [r["samples"][role] for r in note["rounds"][1:] for role in ROLES[:2]]
    return [
        float(np.median([s[key] / (s[key] - s["search_cell_ns"]) for s in samples]))
        for key in ("elapsed_ns", "summed_cell_ns")
    ]


def report(data, stars=None):
    lines = [
        "# Kepler-69 and ZTF transit searches",
        "",
        "Wall times are medians in seconds. The last timing column gives the paired",
        "95% bootstrap interval for the ratio. The three notebook clocks overlap.",
        "Memory is peak RSS in MiB from a separate run of the second arm.",
        "",
        "| Case | Baseline | Arm | Baseline s | Arm s | Ratio | 95% interval | MiB | Status |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in comparisons(data):
        rss = "—" if r["rss"] is None else f"{r['rss']:.1f}"
        lines.append(
            f"| {r['name']} | {r['base']} | {r['arm']} | {np.median(r['a']) / 1e9:.5f} "
            f"| {np.median(r['b']) / 1e9:.5f} | {r['ratio']:.3f} "
            f"| {r['lo']:.3f}–{r['hi']:.3f} | {rss} | {r['status']} |"
        )
    if "notebook" in data:
        process, cells = search_limits(data["notebook"])
        lines += [
            "",
            "## What if both search cells took zero time?",
            "",
            "For each timed stock process, divide its elapsed time by the time left",
            "after removing both search cells, including their plots. The median of",
            f"the ten ratios is {process:.2f}×. Restricting the same calculation to the",
            f"17 cells gives {cells:.2f}×. These estimates assume all other costs stay fixed.",
        ]
    if "survey" in data:
        lines += [
            "",
            "## Survey grid",
            "",
            "| Tier | Objects | Visits | Period trials | Sparse periods | Reference windows |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for tier in data["survey"]["plan"]["tiers"]:
            v = survey.counts([n for _, n in data["survey"]["plan"]["stars"][: survey.TIERS[tier]]])
            lines.append(
                f"| {tier} | {v['targets']} | {v['observations']:,} | {v['trials']:,} "
                f"| {v['sparse_periods']:,} | {v['reference_windows']:,} |"
            )
    if stars is not None:
        control, lo, hi = stars["stock_over_control"]
        ratio, start, end = stars["stock_over_rust"]
        status = "inconclusive"
        if stars["stable"]:
            status = "faster" if stars["faster"] else "no gain established"
        lines += [
            "",
            "## Separate per-star experiment",
            "",
            "Each of 32 stars received three calls per arm in one warm process.",
            "Intervals resample stars and describe this sample only.",
            "",
            f"* Median stock/control ratio of {control:.3f}× with 95% interval {lo:.3f}–{hi:.3f}×.",
            f"* Median stock/Rastropy ratio of {ratio:.3f}× with 95% interval "
            f"{start:.3f}–{end:.3f}× ({status}).",
            f"* {stars['at_least_100']} of 32 point estimates reached 100×.",
        ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    data = collect(args.fresh) if args.fresh else read(HERE / "measurements.json")
    audit(data, published=not args.fresh)
    if args.save:
        with args.save.open("x") as f:
            json.dump(data, f, indent=1, allow_nan=False)
            f.write("\n")
    stars = None
    if "survey" in data and "super" in data["survey"]["series"]:
        folder = args.fresh / "survey" if args.fresh else HERE
        summarize = runpy.run_path(str(HERE / "individual.py"))["summarize"]
        stars = summarize(read(folder / "individual.json"), data["survey"])
        if not args.fresh:
            validate(stars == read(folder / "individual-summary.json"), "per-star summary")
    text = report(data, stars)
    if not args.fresh:
        validate(text == (HERE / "REPORT.md").read_text(), "archived report differs")
    print(text, end="")


if __name__ == "__main__":
    main()
