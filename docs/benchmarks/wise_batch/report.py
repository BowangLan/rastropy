"""Paired timing contrasts for the solver and the subsequent WISE candidate review."""

import csv
import io
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import digest
from docs.benchmarks.wise_batch import study, verify

STAGES = {
    "total": "Entire job",
    "prepare": "Prepare",
    "fit": "Fit",
    "review": "Review",
    "finish": "Finish",
}
PAIRS = {
    "solver": "Switch solver · original review",
    "solver_batch": "Switch solver · batched review",
    "batch_rust": "Batch the review · Rastropy fits",
    "batch_stock": "Batch the review · Astropy fits",
    "both": "Change both steps",
}
ARMS = {
    "astropy": "Astropy",
    "rust": "Rastropy",
    "astropy_batch": "Astropy + batch",
    "rust_batch": "Rastropy + batch",
}
NAMES = {"hosts": "823 observed hosts", "injections": "Single-visit experiment"}
REPLAY = "d7b9c371e3a1fe87ced593545a4bd3a68feda4da93627cc5ce4e589bc85b5ef0"


def load(*, git=False):
    results = {g: verify.read(g, git=git) for g in NAMES}
    a, b = results.values()
    require(a["head"]["package"] == b["head"]["package"], "one public wheel")
    require(a["result"]["counts"] == [13349, 1538], "observed blocks")
    require(
        b["result"]["fits"] == 57154 and b["result"]["counts"] == [312679, 54152], "injected blocks"
    )
    return results


def visits(data):
    out = io.StringIO()
    fields = list(data["hosts"]["visits"][0])
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["group", *(k + "_ns" if k.endswith(verify.CLOCKS) else k for k in fields)])
    for group, w in data.items():
        for row in w["visits"]:
            require(set(fields) == set(row), "visit data")
            writer.writerow([group, *(row[k] for k in fields)])
    return out.getvalue()


def compact(data):
    """A withheld comparison has no ratio or difference in the displayed data."""
    records = {}
    for group, w in data.items():
        pairs = {}
        for key, (left, right) in verify.CONTRASTS.items():
            metrics = {}
            for stage, path in w["comparisons"][key].items():
                metrics[stage] = {}
                for clock, r in path.items():
                    stable = r["decision"] != "Withheld"
                    metrics[stage][clock] = dict(
                        a=r["median"][left],
                        b=r["median"][right],
                        status=r["decision"],
                        ratio=r["ratio"] if stable else None,
                        saved=r["saving"] if stable else None,
                        controls=[r["checks"][left], r["checks"][right]],
                    )
            pairs[key] = dict(
                arms=[ARMS[left], ARMS[right]], metrics=metrics, description=PAIRS[key]
            )
        records[group] = dict(
            pairs=pairs, n=len(w["rounds"]), cpu=w["head"]["host"]["model"], rss=w["rss"]
        )
    return records


def band(x, scale=1, places=3):
    return " to ".join(f"{v * scale:.{places}f}" for v in x[1:])


def interval(v, scale=1):
    return f"{v[0] * scale:.3f} ({band(v, scale)})"


def comparison(r):
    if r["status"] == "Withheld":
        return "—", "—"
    return interval(r["ratio"]), interval(r["saved"], 1000)


def time_table(data):
    lines = [
        "# What did the solver and review changes each save?",
        "",
        "[Design](METHOD.md) · [Jobs](records.json) · [Warm-ups and timed visits](visits.csv)",
        "",
        "Divide the first time by the second inside each matched round. Report the "
        "median of those ratios, with a 95% bootstrap interval. Positive savings "
        "mean the second method took less time. Repeat columns compare each "
        "primary arm with its own repeat. Unstable repeats suppress the speedup and "
        "saving. Durations are medians, so stage times need not add to the displayed total.",
        "",
        "Preparation includes FITS reading for observed hosts, or the calendar "
        "and injected light curves for the experiment. Finishing writes the CSV "
        "or counts all outcomes. Peak RSS includes startup and all work until "
        "the final timed step. Jobs use different machines and different inputs.",
        "",
    ]
    for g, item in compact(data).items():
        info = data[g]["origin"]
        url = f"https://github.com/BowangLan/rastropy/actions/runs/{info['run']}/job/{info['job']}"
        lines += [
            f"## [{NAMES[g]}]({url})",
            "",
            f"{item['cpu']} · {item['n']} rounds · [Journal](evidence/{g}/journal.jsonl)",
            "",
            "| Method | Median peak MiB | Highest peak MiB |",
            "|---|---:|---:|",
        ]
        for arm, r in item["rss"].items():
            label = ARMS[arm.removesuffix("_repeat")] + (
                " repeat" if arm.endswith("_repeat") else ""
            )
            lines.append(f"| {label} | {r['median']:.1f} | {r['peak']:.1f} |")
        lines.append("")
        for clock in verify.CLOCKS:
            lines += [
                "### " + ("CPU time" if clock == "cpu" else "Elapsed time") + " in seconds",
                "",
                "| Change | First | Second | Ratio (95%) | Saved ms (95%) "
                "| First repeat (95%) | Second repeat (95%) | Decision |",
                "|---|---:|---:|---:|---:|---:|---:|---|",
            ]
            for k in PAIRS:
                pair = item["pairs"][k]
                r = pair["metrics"]["total"][clock]
                ratio, saving = comparison(r)
                a, b = map(band, r["controls"])
                lines.append(
                    f"| {PAIRS[k]} | {r['a']:.5f} | {r['b']:.5f} | "
                    f"{ratio} | {saving} | {a} | {b} | {r['status']} |"
                )
            lines += [
                "",
                "| Stage | Astropy | Rastropy | Astropy + batch | Rastropy + batch |",
                "|---|---:|---:|---:|---:|",
            ]
            for stage, label in STAGES.items():
                times = [
                    v
                    for k in ("solver", "solver_batch")
                    for v in (item["pairs"][k]["metrics"][stage][clock][f] for f in ("a", "b"))
                ]
                lines.append(f"| {label} | " + " | ".join(f"{v:.6f}" for v in times) + " |")
            lines += [
                "",
                "<details>",
                "<summary>Stage comparisons and repeat intervals</summary>",
                "",
                "| Change | Step | Ratio (95%) | First repeat | Second repeat | Decision |",
                "|---|---|---:|---:|---:|---|",
            ]
            for k in PAIRS:
                for stage in study.STAGES:
                    r = item["pairs"][k]["metrics"][stage][clock]
                    a, b = map(band, r["controls"])
                    lines.append(
                        f"| {PAIRS[k]} | {STAGES[stage]} | {comparison(r)[0]} | "
                        f"{a} | {b} | {r['status']} |"
                    )
            lines += ["", "</details>", ""]
    lines += [
        "## Replay of the 276 observed candidates",
        "",
        "On one CPU, the four timed programs had identical answers. We also applied "
        "[three stored magnitude conversions](../wise_platform/README.md) to the same "
        "exposures. For each set of inputs the two review methods and both solvers "
        "matched each other. Every parent ID, date, visit count, cut and category in "
        "the output CSV agreed across all three conversions. The numbers below count "
        "scores that differed from [the stored file](evidence/hosts/hosts.csv).",
        "",
        "| Conversion | Changed run scores of 238 | Changed review scores of 38 "
        "| Largest relative change | CSV digest prefix |",
        "|---|---:|---:|---:|---|",
    ]
    raw = (study.HERE / "replayed.json").read_bytes()
    require(digest(raw) == REPLAY, "photometry replay log")
    for row in json.loads(raw)["hosts"]:
        diff = row["changes"]
        high = max(v["maximum"] for v in diff.values())
        lines.append(
            f"| {', '.join(row['hosts'])} | {diff['run']['changed']} | "
            f"{diff['review']['changed']} | {high:.3g} | `{row['csv'][:16]}` |"
        )
    lines += [
        "",
        "Relative changes use the absolute difference divided by the absolute score "
        "from the timed file. This replay holds fluxes fixed for each comparison. "
        "The conversion labels refer to previously collected inputs. We only timed the "
        "two named Linux jobs. [Full fingerprints](replayed.json) · [Replay code](replay.py)",
        "",
    ]
    return "\n".join(lines)
