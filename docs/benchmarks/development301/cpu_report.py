"""Check the secondary single-host comparison and report numerical differences."""

import argparse
import math
from pathlib import Path

from audit import COLUMNS, audit, hashed, load, local, read
from report import LABELS
from study import CASES, HERE, MODES, SIZES, VERSIONS, digest, hits

from docs.benchmarks.development275.schedule import ENV, require, sha

REV = "9715f8d55147ea30a5af44f939229a3f372d69b4"
CHECKSUM = "be9ec232b9f7c9d6e975261e478e169341b4581d87b9d4b351caa3c2bc8cd57d"
URL = "https://github.com/BowangLan/rastropy/actions/runs/50060271280"


def sizes(task):
    if task in SIZES:
        return dict(sources=1059**2, injected=1059**2, **dict.fromkeys(COLUMNS, SIZES[task]))
    if task == "field":
        return dict(kernel=81, result=1059**2)
    return dict(kernel=17, result=3827)


def validate(pair, runs, archived):
    require(set(pair) == {"default", "reduced"}, "pair")
    a, b = pair["default"], pair["reduced"]
    for key in ("host", "sources", "native", "check", "launcher", "versions"):
        require(a[key] == b[key], key)
    host = a["host"]
    require(
        host["environment"] == ENV
        and host["revision"] == REV
        and len(host["cpus"]) == 1
        and host["python"] == VERSIONS[0]
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and a["sources"] == runs["field"]["sources"]
        and a["versions"] == VERSIONS
        and hashed(a["native"])
        and a["check"] == sha(HERE / "compare_cpu.py")
        and a["launcher"] == sha(HERE / "compare.sh"),
        "build or settings",
    )
    require(a["disabled"] == "" and b["disabled"] == "X86_V4", "dispatch mask")
    for record in (a, b):
        require(set(record["cases"]) == set(CASES) and record["targets"].get("exp"), "cases")
        for task, rows in record["cases"].items():
            require(set(rows) == set(MODES), "methods")
            for mode, row in rows.items():
                ident = row["observation"]
                require(hashed(ident) and ident == row["candidate"], "stock and scoped")
                expected = hits(task, 0, "current") if mode == "integrate" else {}
                require(row["dispatch"] == expected, "dispatch")
                deltas = row["differences"]
                if record is a:
                    require(deltas is None, "unexpected difference report")
                    continue
                counts = sizes(task)
                require(set(counts) == set(deltas), "products")
                for name, val in deltas.items():
                    changed = val["changed"]
                    require(
                        val["count"] == counts[name]
                        and 0 <= changed <= counts[name]
                        and 0 <= val["mean"] <= val["maximum"] < math.inf
                        and 0 <= val["scale"] < math.inf
                        and (changed == 0) == (val["maximum"] == 0),
                        "statistics",
                    )
                if ident == a["cases"][task][mode]["observation"]:
                    require(not any(v["changed"] for v in deltas.values()), "same hash")
    if archived:
        require(a["targets"]["exp"] != b["targets"]["exp"], "identical targets")


def matches(sample, records, hosted):
    return sum(
        row["observation"]
        == digest(
            records[t]["reference"][m]
            if hosted
            else records[t]["current" if m == "integrate" else m]
        )
        for t, case in sample["cases"].items()
        for m, row in case.items()
    )


def report(pair, runs, probes, archived):
    print("# How much does NumPy dispatch change these results?\n")
    host = pair["default"]["host"]
    print("Two fresh processes on the same", host["model"], "used one logical CPU,")
    print("the same release build and the same input files. The second process")
    print("set `NPY_DISABLE_CPU_FEATURES=X86_V4`. Each process compared stock")
    print("and scoped results on five tasks and three sampling methods.")
    print("All 30 pairs matched within their respective settings, including")
    print("the 10 pairs that dispatched integrated sampling to Rust.\n")
    print("## Matching whole observations\n")
    print("The counts compare each set of 15 stock observations with the")
    print("[timing records](REPORT.md) and [local probes](local.json). Each")
    print("observation includes hashes of all products, layouts and warnings.")
    print("The larger local injection probes used only the scoped integrated path.\n")
    print("| Setting | NumPy float64 exp / sin / cos | Hosted | Local |")
    print("|---|---|---:|---:|")
    for setting in ("default", "reduced"):
        p = pair[setting]
        targets = " / ".join(p["targets"].get(k, "unknown") for k in ("exp", "sin", "cos"))
        print(
            f"| {setting} | {targets} | {matches(p, runs, True)}/15 | "
            f"{matches(p, probes, False)}/15 |"
        )
    print("\nThe five timed jobs ran on different processors. These columns")
    print("show which settings reproduced all three archived observations")
    print("of each task. A match does not identify a runner's CPU features.\n")
    print("| Task | Matching settings |")
    print("|---|---|")
    for task in CASES:
        same = [
            name
            for name, data in pair.items()
            if all(
                data["cases"][task][mode]["observation"]
                == digest(runs[task]["reference"][mode])
                for mode in MODES
            )
        ]
        print(f"| {LABELS[task]} | {', '.join(same) or 'none'} |")
    print("\n## Stock Astropy compared across settings\n")
    print("Each row compares arrays in the original output units. For M67")
    print("injection, the first product is the rendered stars before addition")
    print("and the final measurement is the change in aperture sum. For")
    print("smoothing the first product is the normalized kernel and the final")
    print("measurement is the filtered field or spectrum. Scale is the largest")
    print("absolute final value in the default run. Counts use numerical")
    print("inequality, so signed zeros compare equal. [All products](cpu.json)")
    print("include the injected plate and separate table columns.\n")
    print("| Task | Method | First changed | Max abs. Δ | Final changed | Max abs. Δ | Scale |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for t in CASES:
        for mode in MODES:
            d = pair["reduced"]["cases"][t][mode]["differences"]
            first, final = (
                (d["sources"], d["increment"]) if t in SIZES else (d["kernel"], d["result"])
            )
            print(
                f"| {LABELS[t]} | {mode} | {first['changed']:,}/{first['count']:,} | "
                f"{first['maximum']:.5g} | {final['changed']:,}/{final['count']:,} | "
                f"{final['maximum']:.5g} | {final['scale']:.5g} |"
            )
    print("\nThe feature mask can affect many operations at once. These data")
    print("cannot isolate an individual transcendental or bound rounding on")
    print("other machines. There is no speed measurement in this comparison.")
    if archived:
        print(f"See the [public job]({URL}), [driver](compare_cpu.py)")
        print("and [reproduction instructions](README.md).")
    elif pair["default"]["targets"] == pair["reduced"]["targets"]:
        print("\nThe reported targets were identical in this rerun.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repeat", type=Path, help="directory containing default.json and reduced.json")
    args = p.parse_args()
    runs = load()
    audit(runs)
    if args.repeat:
        pair = {k: read(args.repeat / (k + ".json")) for k in ("default", "reduced")}
    else:
        require(sha(HERE / "cpu.json") == CHECKSUM, "archived CPU comparison")
        pair = read(HERE / "cpu.json")
    validate(pair, runs, not args.repeat)
    report(pair, runs, local(), not args.repeat)
