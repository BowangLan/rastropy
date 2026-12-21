"""Render all costs, including those for which we do not publish a speedup."""

from docs.benchmarks.long_curve import analysis as a
from docs.benchmarks.long_curve import verify

TITLES = {"full": "Data generation through edge checks", "fit": "Bayesian Blocks fit only"}
CLOCKS = {"cpu": "CPU", "wall": "Elapsed"}


def summary_line(u):
    ratio = u["ratio"]
    if ratio is None:
        return "Withheld (" + " and ".join(u["reason"]) + ")"
    if u["status"] != "Faster":
        return u["status"]
    return f"{ratio[0]:,.2f}× [{ratio[1]:,.2f}, {ratio[2]:,.2f}]"


def table(r, stage, clock):
    s = r[stage][clock]
    lines = [
        f"### {CLOCKS[clock]} · {TITLES[stage]}",
        "",
        "| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, label in a.ARMS.items():
        t = s["times"][k]
        value = summary_line(s["comparisons"][k]) if k != "A" else "Reference"
        lines.append(
            f"| {label} | {t['median']:,.6f} | {t['low']:,.6f} | {t['high']:,.6f} "
            f"| {t['spread']:.4f} | {value} |"
        )
    return lines


def raw(rows):
    lines = [
        "## All visits in execution order",
        "",
        "CPU and elapsed columns use seconds. Peak resident memory covers the process, "
        "including installation checks. A larger value for a single visit can reflect "
        "different temporary storage or operating-system behavior.",
        "",
        "| Round | Samples | Method | Full CPU | Full elapsed | Fit CPU | Fit elapsed | Peak MiB |",
        "|---:|---:|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        v = r["visit"]
        values = " | ".join(f"{v[k][c] / a.SECOND:,.6f}" for k in a.STAGES for c in a.CLOCKS)
        lines.append(
            f"| {r['index'] + 1} | {r['n']:,} | {a.ARMS[v['arm']]} | {values} "
            f"| {v['kib'] / 1024:.1f} |"
        )
    return lines


def render(doc, results):
    meta = doc["header"]
    model = meta["host"]["model"]
    cpu = meta["host"]["cpus"][0]
    lines = [
        "# One long simulated dimming event, nine matched rounds",
        "",
        "[Overview](README.md) · [Timing plan](METHOD.md) · [Raw journal](visits.jsonl) · "
        "[Nanosecond costs](visits.csv) · [Summaries](estimates.csv)",
        "",
        "## Did the fits agree?",
        "",
        "Every fresh Astropy, direct Rastropy and scoped Astropy process returned the "
        "same boundaries and ordered binary64 edges as the stock challenge on that input. "
        "All 18 accelerated calls ran in Rust and all nine stock processes ran without "
        "importing Rastropy. The input arrays were unchanged. No visit emitted a warning.",
        "",
        "| Samples | Rounds | Injected interval | Fitted interval | Shared samples |",
        "|---:|---:|---|---|---:|",
    ]
    for n, r in results.items():
        v = r["observation"]
        left, right = v["injected"]
        x, y = v["boundaries"][1:3]
        overlap = max(0, min(right, y) - max(left, x))
        lines.append(
            f"| {n:,} | {len(r['rounds'])} | [{left}, {right}) | [{x}, {y}) "
            f"| {overlap} / {right - left} |"
        )
    lines.extend(
        [
            "",
            "The right index is exclusive. Agreement with the Astropy fit does not imply "
            "perfect recovery of the injected samples. These two simulated curves share "
            "a generation recipe. They do not estimate recovery on other populations.",
            "",
            "## Reading the time ranges",
            "",
            "The primary comparison uses process CPU seconds for the full observation procedure. "
            "Median ratios pair the same input and round. The bracketed range runs from fastest "
            "Astropy divided by slowest candidate to slowest Astropy divided by fastest candidate. "
            "Every ratio from every pairing lies in this range by monotonicity of division for "
            "positive arguments. It is an observed range without a confidence level.",
            "",
            "We withhold the ratio if **either** series has a maximum above 1.05 times its "
            "minimum. Stock means Astropy. Candidate means the implementation in that row. "
            "The lower bound must exceed 1.05 for a gain and reach 100 for a 100× result. "
            "Use full-precision integer timings for the checks. All visits stay in the record.",
        ]
    )
    for n, r in results.items():
        lines.extend(
            [
                "",
                f"## {n:,} observations",
                "",
                "Each peak covers all visits for that input and method.",
                "",
                "| Call | Maximum RSS in MiB |",
                "|---|---:|",
            ]
        )
        for k, label in a.ARMS.items():
            lines.append(f"| {label} | {r['peak'][k] / 1024:.1f} |")
        for stage in a.STAGES:
            for clock in a.CLOCKS:
                lines.extend(["", *table(r, stage, clock)])
    lines.extend(
        [
            "",
            *raw(doc["rows"]),
            "",
            "## Conditions and limits",
            "",
            f"All workers ran sequentially on logical CPU {cpu} of the same {model}. "
            "The development host was shared. Other work competed for CPU time, cache and memory "
            "during the experiment, including other tests and public-wheel checks on CPUs 0 and 2. "
            "Contention can affect CPU as well as elapsed time. We did not remove any slow "
            "round or reuse measurements from the initial experiment.",
            "",
            "The full measurement includes generating the seeded inputs, hashing arrays, fitting "
            "and extracting and checking boundaries. Fit measurements include dispatch tracing in "
            "the Rust workers and scope entry and exit in the scoped worker. Interpreter startup, "
            "imports and installation checks are excluded. See the [worker](worker.py).",
            "",
            f"The journal starts at `{meta['started']}` and ends at `{doc['completed']}`. "
            "CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and the "
            "[public Linux x86-64 wheel](../../releases/preview-20261221-b6811fd/builds.json) "
            "were fixed. "
            f"The [measured files](https://github.com/BowangLan/rastropy/tree/{verify.REVISION}/"
            "docs/benchmarks/long_curve) and [journal](visits.jsonl) are checked by "
            "[verify.py](verify.py). The [algorithm analysis](../gaussian_pruning/PROOF.md) "
            "states the arithmetic assumptions. Universal equivalence and a worst-case "
            "subquadratic bound do not follow from these runs.",
            "",
        ]
    )
    return "\n".join(lines)
