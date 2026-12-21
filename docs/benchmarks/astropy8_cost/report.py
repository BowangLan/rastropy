"""Tables with absolute timings, matched differences, uncertainty and cross-host agreement."""

from docs.benchmarks.astropy8_cost import analysis as a
from docs.benchmarks.astropy8_cost import graphic, study, verify

GIT = "https://github.com/BowangLan/rastropy"
CLOCK = {"cpu": "CPU time", "wall": "Elapsed time"}


def bounds(arr, scale=1, digits=3):
    return " to ".join(f"{v * scale:.{digits}f}" for v in arr[1:])


def times(results, clock):
    lines = [
        "## " + CLOCK[clock],
        "",
        "The two complete workloads include the eclipse search or the infrared pipeline.",
        "The final table isolates the Bayesian Blocks calls within that pipeline.",
        "Values are medians of eight rounds. A positive paired saving favors Rastropy.",
        "",
    ]
    for k, label in a.NAMES.items():
        scale, unit = (1, "s") if k == "j1637" else (1000, "ms")
        lines.extend(
            [
                f"### {label} · {CLOCK[clock]} ({unit})",
                "",
                "| Platform | Astropy | Rastropy | Time saved | 95% "
                "interval for saving | Ratio | 95% interval for ratio |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for host, site in results.items():
            item = site["times"][k][clock]
            first, second = (item["median"][arm] * scale for arm in a.PRIMARY)
            if item["decision"] == "Withheld":
                ratio = "Withheld"
                limits = "—"
            else:
                ratio = f"{item['ratio'][0]:.3f}× ({item['decision'].lower()})"
                limits = bounds(item["ratio"])
            lines.append(
                f"| {a.PLATFORM[host]} | {first:,.3f} | {second:,.3f} | "
                f"{item['saving'][0] * scale:+,.3f} | "
                f"{bounds(item['saving'], scale)} | {ratio} | {limits} |"
            )
        lines.append("")
    return lines


def controls(results):
    lines = [
        "## How repeatable were the timings?",
        "",
        "Intervals below compare Astropy with an independent Astropy control and",
        "Rastropy with an independent Rastropy control. Each ratio uses the same",
        "eight matched rounds. Both 95% intervals must fit within 0.95 to 1.05.",
        "A failed check withholds a speedup even if the two medians are far apart.",
        "The comparison uses the unrounded limits. These intervals characterize",
        "the recorded rounds on one runner, excluding variation between machines.",
        "",
        "| Platform | Workload | Clock | Astropy control | Rastropy control | Decision |",
        "|---|---|---|---:|---:|---|",
    ]
    for k, site in results.items():
        for task, name in a.NAMES.items():
            for c, label in CLOCK.items():
                r = site["times"][task][c]
                lower, upper = (bounds(r["checks"][v], digits=5) for v in a.PRIMARY)
                lines.append(
                    f"| {a.PLATFORM[k]} | {name} | {label} | {lower} | {upper} | {r['decision']} |"
                )
    lines.extend(
        [
            "",
            "Ratios compare Astropy to Rastropy within each matched round. The median",
            "of the ratios can differ from the ratio of the displayed medians. The same",
            "applies to differences. Intervals resample all four visits together,",
            "10,000 times. See the [frozen decision rules](METHOD.md),",
            "[individual visits](visits.csv) including warm-ups and [full-precision",
            "estimates](estimates.csv). The audit CSV retains unqualified ratios for",
            "recomputation. Use its decision column before quoting a result.",
            "",
        ]
    )
    return lines


def resources(results):
    lines = [
        "## CPU and memory",
        "",
        "These jobs used the same Python, NumPy and Astropy versions.",
        "The Linux jobs bound each process to one logical CPU. The Apple",
        "Silicon job used one worker without binding it to a particular core.",
        "Compare the two methods on a machine. Differences in operating system,",
        "CPU and concurrent load rule out ranking the three platforms.",
        "",
        "| Job | Processor or CPU identifier | Kernel | Logical CPU |",
        "|---|---|---|---|",
    ]
    for host, site in results.items():
        label = a.PLATFORM[host]
        cpu = site["affinity"][0] if site["affinity"] else "Unbound"
        url = f"{GIT}/actions/runs/{verify.RUN}/job/{verify.JOBS[host]}"
        lines.append(f"| [{label}]({url}) | {site['processor']} | {site['kernel']} | {cpu} |")
    lines.extend(
        [
            "",
            "Process peak resident memory in MiB includes setup through the end of",
            "each complete workload. The fit interval has no separate memory estimate.",
            "The maximum is taken over the eight scored visits of each primary arm.",
            "",
            "| Platform | Workload | Astropy median | "
            "Rastropy median | Astropy max | Rastropy max |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for host, site in results.items():
        for task, doc in site["rss"].items():
            values = [doc[k][s] for s in ("median", "maximum") for k in a.PRIMARY]
            tail = " | ".join(f"{t:.1f}" for t in values)
            lines.append(f"| {a.PLATFORM[host]} | {a.NAMES[task]} | {tail} |")
    return [*lines, ""]


def agreements(data):
    metrics = a.agreement(data)
    digests = metrics["digests"]
    columns = metrics["fields"]
    lines = [
        "## Did the methods find the same signals?",
        "",
        "Yes, on the same machine. We checked both outputs on every visit, including warm-ups.",
        "Each job used its own local Astropy reference. A check covers scientific results,",
        "input arrays, method restoration, warnings, field layouts and Rust dispatch.",
        "",
        "- **Eclipse search.** The two methods returned identical arrays on each host.",
        "  Both equal maxima contained the same 15 ZTF observations. The first fell",
        "  1.22 frequency steps from the published period. That misses the one-step cutoff.",
        "  The second was 0.22 steps away. Faster evaluation preserved that ambiguity.",
        "  Each periodogram also matched the earlier "
        "[Astropy 7 calculation](../release_replay/README.md)",
        "  for the same target architecture. The last bits of some transit times still",
        "  differ between x86 and ARM. No cross-version speedup follows from this check.",
        "- **Infrared search.** We checked 317,755 exposures from 823 sources,",
        "  805 eligible hosts, 1,610 single-band fits and all 13,349 edges on every visit.",
        "  Each timed CSV matched the independent installation check byte-for-byte.",
        "  Each host used its own prepared inputs for both solvers.",
        "",
        "### How much did the stored predictions vary between installations?",
        "",
        "The public **download** check ran on all three Python versions on all three",
        "machines. Only Python 3.12 supplied timing samples. The nine checks produced",
        f"{digests['samples']} distinct fingerprints for "
        f"prepared visits, {digests['edges']} for block",
        f"edges and {digests['file']} for prediction "
        f"CSVs. We compared each of the {metrics['pairs']}",
        "pairs of files by source identifier. The maximum count below is over pairs,",
        "so counts in different columns need not occur together.",
        "",
        "| Observable | Largest difference between two files |",
        "|---|---:|",
        f"| Rows with any changed field | {metrics['rows']} of 823 |",
        f"| Visit count | {columns['visits']} sources |",
        f"| Variability cut | {columns['passes']} sources |",
        f"| Start or end, counted separately | {columns['first']} starts, {columns['last']} ends |",
        f"| Band peak time | {columns['peak_w1']} W1, {columns['peak_w2']} W2 |",
        f"| Predicted date | {columns['date']} sources |",
        f"| Score | {columns['score']} sources |",
        f"| Largest absolute score difference where both exist | {metrics['score']:.8g} |",
        f"| Values present in just one file | {metrics['missing']} cells |",
        "",
        "The variability flag is separate from the detection of adjacent excesses in",
        "both bands. The sample was selected for known flares. The count of detections",
        "cannot establish the false-positive rate in the full sky.",
        "",
    ]
    return lines


def records(data):
    lines = [
        "## Downloads and provenance",
        "",
        f"The jobs ran [the published wheels]({GIT}/releases/tag/{study.TAG})",
        f"using [this measurement checkout]({GIT}/tree/{verify.REVISION}).",
        "[Archive checksums](downloads.json) bind the job, downloaded records and CSVs.",
        "Each journal contains one warm-up round and eight scored rounds of four",
        "visits each. Each journal contains both CPU and elapsed times.",
        "",
        "| Runner | Installation checks | Timed infrared | Timed eclipse |",
        "|---|---|---|---|",
    ]
    for k, d in data.items():
        links = " · ".join(
            f"[{v[0]['versions']['python']}]({k}/{key}/public.json)"
            for key, v in d["installs"].items()
        )
        lines.append(
            f"| {a.PLATFORM[k]} | {links} | [36 visits]({k}/infrared/journal.jsonl) | "
            f"[36 visits]({k}/j1637/journal.jsonl) |"
        )
    return [*lines, ""]


def render(results, data):
    return "\n".join(
        [
            "# Astropy 8.0.3 and Rastropy on three platforms",
            "",
            "[Methods](METHOD.md) · [Offline comparison](compare.html) · [Reproduce](README.md)",
            "",
            "<picture>",
            '  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">',
            f'  <img src="comparison.svg" alt="{graphic.description(results)}">',
            "</picture>",
            "",
            *times(results, "cpu"),
            *agreements(data),
            *times(results, "wall"),
            *controls(results),
            *resources(results),
            *records(data),
        ]
    )
