"""Build the printable timing, work and recovery tables."""

import json
from collections import Counter

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.gaussian_pruning import study, verify, work
from docs.benchmarks.populations.charts import CASES as ORIGINAL

PROJECT = verify.PROJECT
RUN = f"{PROJECT}/actions/runs/{verify.RUN}"
LABELS = {
    **{name: ORIGINAL[name] for name in ("low", "flare", "binary", "agn", "gj1243")},
    "noise": ("Noise only", "10 × 5,000 points"),
    "excursion": ("One bright interval", "10 × 5,000 points"),
    "frequent": ("Frequent changes", "10 × 5,000 points"),
    "quiet50": ("Noise only", "1 × 50,000 points"),
    "dip50": ("One faint interval", "1 × 50,000 points"),
}
OBSERVED = tuple(LABELS)[:5]
WORK = study.HERE / "work.json"
WORK_SHA = "61c9abce1c0725c4ea7e31f4ba3d03900b897e77d73f958b353177fc506726aa"
NAMES = dict(stock="Astropy", reverse="Earlier Rust", rust="Rastropy")
STAGES = dict(
    cpu="Complete job, CPU",
    wall="Complete job, elapsed",
    fit_cpu="Fitting only, CPU",
    fit_wall="Fitting only, elapsed",
)


def summaries(docs):
    require(set(LABELS) == set(docs) == set(study.CASES), "all workloads")
    require(sha(WORK) == WORK_SHA, "score counts")
    audit = json.loads(WORK.read_bytes())
    require(set(audit) == set(docs), "coverage")
    data = {}
    for case, (title, sub) in LABELS.items():
        doc = docs[case]
        row = data[case] = verify.analyze(doc)
        study.verify_outcome(case, row["output"])
        counts = audit[case]
        work.check(case, counts)
        for k in ("input", "edges"):
            require(counts[k] == row["output"][k], "reconstructed fit")
        curves = counts["curves"]
        partitions = [c["blocks"] for c in curves]
        result = row["output"]
        expected = [result["rows"]] if case in study.LONG else result["blocks"]
        require(partitions == expected, "all block counts")
        totals = {
            attr: sum(c[attr] for c in curves)
            for attr in ("points", "blocks", "exhaustive", "reverse", "forward", "total", "proven")
        }
        totals.update(
            curves=len(curves),
            starts=sum(c["trigger"] is not None for c in curves),
            statuses=dict(Counter(c["status"] for c in curves)),
            accepted=sum(c["status"] in ("one block", "certified") for c in curves),
        )
        row.update(title=title, subtitle=sub, observed=case in OBSERVED, work=totals)
    return data


def interval(triple, places=3):
    def f(value):
        return f"{value:,.{places}f}"

    return f"{f(triple[0])} [{f(triple[1])}, {f(triple[2])}]"


def scale(value):
    if value >= 1:
        return f"{value:,.2f} s"
    if value >= 0.001:
        return f"{value * 1e3:,.2f} ms"
    return f"{value * 1e6:,.1f} µs"


def case_name(k, d):
    extra = "" if d["observed"] else f" · {d['subtitle']}"
    return f"[{d['title']}{extra}]({k}.json)"


def disposition(item):
    return "≥100×" if item["hundred"] else item["decision"]


def timing(lines, data, clock):
    lines += [
        f"## {STAGES[clock]}",
        "",
        "Median seconds per job, including every curve in the named set. "
        "Each implementation has an independent repeat in the next column.",
        "",
        "| Case | Astropy | Repeat | Earlier Rust | Repeat | Rastropy | Repeat |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, d in data.items():
        c = d["clocks"][clock]
        med = {**c["earlier"]["median"], **c["current"]["median"]}
        seconds = " | ".join(f"{med[a]:.7f}" for a in study.ARM)
        lines.append(f"| {case_name(k, d)} | {seconds} |")
    for label, (a, _, b, _) in verify.PAIRS.items():
        lines += [
            "",
            f"### {NAMES[a]} time divided by {NAMES[b]} time",
            "",
            "| Case | Ratio [95% interval] | Saved seconds | First control | Second control "
            "| Decision |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for k, d in data.items():
            s = d["clocks"][clock][label]
            lines.append(
                f"| {case_name(k, d)} | {interval(s['ratio'])} | {s['saving'][0]:.7f} | "
                f"{interval(s['checks'][a], 4)} | {interval(s['checks'][b], 4)} | "
                f"{disposition(s)} |"
            )


def report(data):
    lines = [
        "# Comparing Gaussian Bayesian Blocks on ten workloads",
        "",
        "[Main results](README.md) · [Design](METHOD.md) · [Solver argument](PROOF.md) · "
        f"[Measurements]({RUN}) · [Score counts](work.json)",
        "",
        "Each row is one complete workload on one logical CPU. Every visit with all six "
        "workers must produce the same scientific record and file bytes. Timing starts "
        "at local input or simulation and ends at saved ECSV. Fitting includes the "
        "public function, dispatch, prior, every fit and the Python loop.",
        "",
        "Warmups are excluded from times. Each of twelve rows of the balanced schedule "
        "contains a batch for each worker. Divide by its batch size before reporting "
        "seconds. Take ratios within rounds before the median. Saved seconds are also "
        "paired medians. Brackets contain the 2.5th and 97.5th percentiles of 10,000 "
        "resamples of complete rounds.",
        "",
        "Each control divides an implementation's primary time by its repeat. A ratio "
        "is withheld if either control interval extends outside 0.95–1.05. Raw values "
        "stay visible. Faster requires a median above 1.05 and a lower bound above one. "
        "The ≥100× label also requires that lower bound to reach 100. Slower requires "
        "a median below 0.95 and an upper bound below one. Other results are inconclusive. "
        "Different clocks have separate decisions.",
        "",
        "[CPU](#complete-job-cpu) · [Elapsed](#complete-job-elapsed) · "
        "[Fit CPU](#fitting-only-cpu) · [Fit elapsed](#fitting-only-elapsed) · "
        "[Memory](#peak-memory) · [Candidate scores](#candidate-scores)",
        "",
    ]
    for clock in STAGES:
        timing(lines, data, clock)
        lines.append("")
    lines += [
        "## Peak memory",
        "",
        "Maximum resident memory in MiB over each worker's lifetime, including the warmup "
        "and checks. The second value is the independent repeat. Host names identify "
        "the CPU model. Links go to the job logs.",
        "",
        "| Workload | Batch | CPU | Astropy | Earlier Rust | Rastropy |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for k, d in data.items():
        peaks = [
            f"{d['peak'][a]:.2f} / {d['peak'][b]:.2f}"
            for a, b in (("stock", "control"), ("reverse", "previous"), ("rust", "repeat"))
        ]
        cpu = f"[{d['model']}]({RUN}/job/{verify.JOBS[k]})"
        lines.append(f"| {case_name(k, d)} | {d['batch']} | {cpu} | {' | '.join(peaks)} |")
    lines += [
        "",
        "## Candidate scores",
        "",
        "One score evaluates one possible last block. Counts are reconstructed in "
        "[Python and NumPy](work.py) outside the clocks. Full enumeration visits all "
        "intervals. The earlier implementation visits a contiguous suffix of starts. "
        "Rastropy may begin that way, try a forward pass and resume the reverse scan. "
        "The last column includes both passes, including any discarded attempt. "
        "A forward score has extra work to maintain the possible means. These counts "
        "are neither instruction counts nor timing estimates.",
        "",
        "| Case | Points | Curves | Blocks | Accepted / attempted | Full enumeration "
        "| Earlier Rust | New reverse | New forward | New total |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, d in data.items():
        c = d["work"]
        lines.append(
            f"| {case_name(k, d)} | {c['points']:,} | {c['curves']} | {c['blocks']:,} | "
            f"{c['accepted']} / {c['starts']} | {c['exhaustive']:,} | {c['reverse']:,} | "
            f"{c['total'] - c['forward']:,} | {c['forward']:,} | {c['total']:,} |"
        )
    lines += [
        "",
        "## Detection and recovery",
        "",
        "All three implementations gave the answers below. For the three sets of "
        "shorter simulations the middle columns count exact internal boundary matches, "
        "missed changes and additional fitted changes. The two endpoints are excluded.",
        "",
        "| Simulation | Exact | Missed | Additional |",
        "|---|---:|---:|---:|",
    ]
    for k in study.base.SIMULATED:
        counts = data[k]["output"]["hits_missed_extra"]
        tally = " | ".join(str(sum(group)) for group in zip(*counts, strict=True))
        lines.append(f"| {case_name(k, data[k])} | {tally} |")
    lines += [
        "",
        "For the two long simulations each index is the first sample of a new block. "
        "The final index is one beyond the last observation. Indices start at zero.",
        "",
        "| Simulation | Injected boundaries | Returned indices |",
        "|---|---|---|",
    ]
    for k in study.LONG:
        out = data[k]["output"]
        lines.append(f"| {case_name(k, data[k])} | {out['truth']} | {out['indices']} |")
    score = data["gj1243"]["output"]["score"]
    lines += [
        "",
        f"The GJ 1243 flare search returned {score['predictions']:,} candidates. It matched "
        f"{score['matches']:,} of {score['catalog']:,} labels by overlap and "
        f"{score['strict']:,} under the stricter test. See the "
        "[original detector comparison](../populations/README.md) for definitions, "
        "shifted controls and alternative detectors. Other observed series are unlabeled "
        "here. A fitted change alone is not evidence of a flare.",
        "",
    ]
    return "\n".join(lines)
