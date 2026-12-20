"""Publish measured end-to-end and fitter performance, including negative controls."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.populations.study import ARMS, CLOCKS, COUNTS, HERE
from docs.benchmarks.populations.verify import JOBS, PROJECT, RUN, analyze, read
from scripts.paired_bars import elapsed

CASES = {
    "gj1243": ("GJ 1243 flare search", "434,164 samples · 123 segments"),
    "low": ("Kepler-69 · low scatter", "4,067 points · quarter 10"),
    "flare": ("GJ 1243 · long cadence", "3,670 points · quarter 10"),
    "binary": ("KIC 9832227 · binary", "4,176 points · quarter 10"),
    "agn": ("KIC 9650712 · active galaxy", "4,084 points · quarter 10"),
    "xray": ("Chandra · 47 Tuc", "4,382 photons · two apertures"),
    "wise": ("NEOWISE · one galaxy", "22 visits per band · W1 and W2"),
    "noise": ("Noise alone", "10 simulations · 5,000 samples each"),
    "excursion": ("One bright excursion", "10 simulations · 5,000 samples each"),
    "frequent": ("Frequent changes", "10 simulations · 5,000 samples each"),
}
OUTCOMES = {
    "low": (
        "Lower-scatter exoplanet host. This quarter alone cannot establish constant brightness."
    ),
    "flare": (
        "Frequent changes leave little work for the solver. This is "
        "distinct from the short-cadence flare detector."
    ),
    "binary": (
        "Segmentation alone does not give an orbital period. The repeat "
        "check for the fitting stage failed."
    ),
    "agn": (
        "Changes are measured in pipeline-corrected flux. Slow trends can "
        "be affected by detrending."
    ),
    "xray": (
        "Event fitness uses repeated photon times. The job includes "
        "decompressing a level 2 event file."
    ),
    "wise": (
        "Read 288 exposure rows. Average accepted exposures per visit and fit W1 and W2 separately."
    ),
    "noise": (
        "None of the ten pure-noise series had an internal boundary. No "
        "candidate intervals could be pruned."
    ),
    "excursion": "All 20 known changes were found exactly. There were no extra boundaries.",
    "frequent": (
        "All 990 known changes were found exactly. Both solvers also placed five extra boundaries."
    ),
    "gj1243": (
        "A full search for flares in short-cadence photometry. The detector "
        "sees residuals and errors, without the catalog."
    ),
}
LABELS = {
    "four": "At least four human identifications",
    "fewer": "Fewer than four",
    "long": "At least 20 minutes",
    "short": "Under 20 minutes",
    "complex": "Complex",
    "classical": "Classical",
}


def fmt(x, d=2):
    center, low, high = x
    return f"{center:.{d}f} [{low:.{d}f}, {high:.{d}f}]"


def table_row(n, d):
    return f"{n:,}/{d:,} ({100 * n / d:.2f}%)"


def comparisons():
    require(set(CASES) == set(COUNTS), "case list")
    rows = {}
    for name, (label, sub) in CASES.items():
        doc = read(name)
        result = analyze(doc)
        blocks = sum(result["outcome"]["blocks"]["blocks"])
        comment = OUTCOMES[name]
        if name in ("noise", "excursion", "frequent"):
            expected = {"noise": [0, 0, 0], "excursion": [20, 0, 0], "frequent": [990, 0, 5]}[name]
            counts = result["outcome"]["blocks"]["hits_missed_extra"]
            require(
                [sum(c) for c in zip(*counts, strict=True)] == expected, "changed recovery summary"
            )
        if name == "binary":
            require(result["clocks"]["fit_wall"]["decision"] == "Withheld", "check fitter summary")
        result.update(
            label=label, sub=sub, blocks=blocks, comment=comment, model=doc["host"]["model"]
        )
        rows[name] = result
    return rows


def chart_rows(data, clock="wall"):
    rows = []
    for name, d in data.items():
        stats = d["clocks"][clock]
        times = stats["median"]
        detail = d["sub"]
        if name in ("noise", "excursion", "frequent"):
            detail = f"10 × 5,000 · {100 * d['work']['share']:.2f}% of scores"
        rows.append(
            dict(
                id=name,
                label=d["label"],
                detail=detail,
                times=dict(stock=times["stock"] * 1e3, current=times["rust"] * 1e3),
                score=dict(
                    paired=stats["ratio"],
                    decision=stats["decision"],
                    stable=stats["decision"] != "Withheld",
                ),
            )
        )
    return rows


def recovery(outcome):
    primary = outcome["blocks"]["score"]
    other = outcome["threshold"]["score"]
    measures = {
        "Two common samples": ("matches", "catalog"),
        "Also ≥50% overlap": ("strict", "catalog"),
        "Matched fraction of candidates": ("matches", "predictions"),
        "Stricter fraction of candidates": ("strict", "predictions"),
        "Rotation control, fraction of catalog": ("shifted", "catalog"),
    }
    rows = {}
    for label, (a, b) in measures.items():
        rows[label] = [[s[a], s[b]] for s in (primary, other)]
    for key, label in LABELS.items():
        rows[label] = [s[key] for s in (primary, other)]
    return rows


def report(data):
    out = [
        "# Time and signal recovery by workload",
        "",
        "[Summary](README.md) · [Protocol](METHOD.md) · [Verifier](verify.py) · "
        "[Interactive chart](compare.html) · [Candidate counts](candidates.json)",
        "",
        "Total includes file input or simulation, fitting, detection where applicable "
        "and ECSV output. Fit covers the calls to `bayesian_blocks`. Clock values "
        "are median seconds except for paired differences, shown in milliseconds. "
        "Brackets give 95% intervals for paired statistics. A withheld estimate "
        "failed at least one repeat check. See the raw files for all individual visits.",
        "",
        "## Measured time",
        "",
        "| Case | Stage | Astropy (s) | Repeat | Rastropy "
        "(s) | Repeat | Ratio | Saved (ms) | Decision |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, d in data.items():
        for k in CLOCKS:
            s = d["clocks"][k]
            times = " | ".join(f"{s['median'][arm]:.6f}" for arm in ARMS)
            saved = fmt([v * 1e3 for v in s["saving"]], 3)
            out.append(
                f"| [{name}]({name}.json) | {k} | {times} | "
                f"{fmt(s['ratio'])} | {saved} | {s['decision']} |"
            )
    out.extend(
        [
            "",
            "## Repeat checks",
            "",
            "For each method, divide the first process time by the independent repeat "
            "from the same round. Require both 95% intervals inside [0.95, 1.05].",
            "",
            "| Case | Clock | Astropy ÷ repeat | Rastropy ÷ repeat | Qualified at ≥100× |",
            "|---|---|---:|---:|---|",
        ]
    )
    for name, d in data.items():
        for k in CLOCKS:
            s = d["clocks"][k]
            x = s["checks"]
            out.append(
                f"| {name} | {k} | {fmt(x['stock'], 4)} | "
                f"{fmt(x['rust'], 4)} | {'yes' if s['hundred'] else 'no'} |"
            )
    out.extend(
        [
            "",
            "## Process peaks and dispatch",
            "",
            "Maximum per-process RSS in MiB includes imports and verification. Each "
            "accelerated process made the listed number of native calls per scored "
            "round. Neither original process imported Rastropy. Both accelerated "
            "processes had zero fallbacks. All output checks also passed in warm-up.",
            "",
            "| Run | Model | Rounds | Calls | Astropy | Repeat | Rastropy | Repeat |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, d in data.items():
        link = f"{PROJECT}/actions/runs/{RUN}/job/{JOBS[name]}"
        peaks = " | ".join(f"{d['peak'][arm]:.2f}" for arm in ARMS)
        out.append(
            f"| [{name}]({link}) | {d['model']} | {d['rounds']} | {COUNTS[name]} | {peaks} |"
        )
    out.extend(
        [
            "",
            "## Segmentation and amount of work",
            "",
            "Blocks are summed across series. Candidate scores are reconstructed "
            "outside the clocks by [following the discard decisions](pruning.py) "
            "with NumPy. Each predicted partition must match the host output bytes. "
            "The count concerns the Gaussian recurrence only. NEOWISE uses a "
            "different prior and Chandra uses a different fitness.",
            "",
            "| Case | Data | Blocks | Scores evaluated | All possible | Evaluated (%) |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for name, d in data.items():
        w = d.get("work")
        work = (
            f"{w['visited']:,} | {w['possible']:,} | {100 * w['share']:.4f}" if w else "— | — | —"
        )
        out.append(f"| {name} | {d['sub']} | {d['blocks']:,} | {work} |")
    gj = data["gj1243"]
    out.extend(
        [
            "",
            "## Flare recovery",
            "",
            "The table uses one prediction per match. Main strata use the two-sample "
            "rule. The stricter rule adds an overlap requirement and repeats the "
            "one-to-one assignment. The rotation check only concerns the loose match.",
            "",
            "| Measure | Blocks with either solver | Individual threshold |",
            "|---|---:|---:|",
        ]
    )
    for label, (a, b) in recovery(gj["outcome"]).items():
        out.append(f"| {label} | {table_row(*a)} | {table_row(*b)} |")
    out.extend(
        [
            "",
            "The threshold baseline has no segmentation and produces different "
            "candidate ranges. Its median costs, controls and peaks are shown "
            "separately. It does not enter an Astropy speed comparison.",
            "",
            "| Clock | Threshold (s) | Repeat (s) | Ratio | Stable |",
            "|---|---:|---:|---:|---|",
        ]
    )
    for k, v in gj["threshold"].items():
        out.append(
            f"| {k} | {v['seconds']:.6f} | {v['repeat']:.6f} | "
            f"{fmt(v['check'], 4)} | {'yes' if v['stable'] else 'no'} |"
        )
    out += [
        "",
        f"Peak memory was {gj['peak']['threshold']:.2f} MiB "
        f"and {gj['peak']['again']:.2f} MiB for the repeat.",
    ]
    return "\n".join(out) + "\n"


def html(data):
    template = (HERE / "explorer.html").read_text()
    payload = json.dumps(
        dict(cases=data, metrics=recovery(data["gj1243"]["outcome"])),
        separators=(",", ":"),
        allow_nan=False,
    )
    require("<" not in payload and template.count("@@DATA@@") == 1, "inline data")
    return template.replace("@@DATA@@", payload)


def files():
    data = comparisons()
    result = {"REPORT.md": report(data), "compare.html": html(data)}
    for name, clock, title in [
        ("elapsed", "wall", "Light curves to saved tables"),
        ("fitting", "fit_wall", "Bayesian Blocks fitting only"),
    ]:
        rows = chart_rows(data, clock)
        for small in (True, False):
            subtitle = (
                "One CPU · time per task"
                if small
                else (
                    "One CPU · observations above, controlled "
                    "simulations below · each row starts at zero"
                )
            )
            result[name + ("-mobile" if small else "") + ".svg"] = elapsed(
                rows, title, subtitle, small
            )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    for name, content in files().items():
        if args.check:
            require((HERE / name).read_bytes() == content.encode(), name)
        else:
            (HERE / name).write_text(content)
        print(name)
