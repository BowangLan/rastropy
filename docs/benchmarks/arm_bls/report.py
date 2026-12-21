"""Report the within-machine comparisons separately from the scientific acceptance checks."""

import json

from docs.benchmarks.arm_bls import analysis as a
from docs.benchmarks.arm_bls import graphic, study, verify
from docs.benchmarks.development275.schedule import require

BASE = "https://github.com/BowangLan/rastropy"


def interval(x):
    m, low, high = x
    return f"{m:.3f} ({low:.3f} to {high:.3f})"


def timings(results, clock):
    lines = [
        f"## {a.CLOCKS[clock]}",
        "",
        "Median seconds for the primary visits. Each row measures the entire BLS",
        "search on an already prepared grid. Downloads, imports, preparation and",
        "verification are excluded.",
        "",
        "| Platform | Astropy | Public preview | NEON build | NEON vs. Astropy |",
        "|---|---:|---:|---:|---:|",
    ]
    for k, d in results.items():
        r = d["clock"][clock]
        vals = " | ".join(f"{r['median'][arm]:.3f}" for arm in a.NAMES)
        lines.append(
            f"| {a.PLATFORMS[k]} | {vals} | {graphic.verdict(r['pairs']['stock / rust'])} |"
        )
    lines += [
        "",
        "Within a pair, divide the first time by the second or subtract the",
        "second from the first. Entries show the median of six paired values",
        "and a 95% bootstrap interval. The repeat test determines whether a",
        "comparison qualifies for interpretation. Unstable estimates remain",
        "in [the CSV](estimates.csv) for audit.",
        "",
        "| Platform | First / second | Time ratio | Seconds saved | Result |",
        "|---|---|---:|---:|---|",
    ]
    for k, d in results.items():
        for pair, r in d["clock"][clock]["pairs"].items():
            x, _, y, _ = study.PAIRS[pair]
            ok = r["decision"] != "Withheld"
            ratio = interval(r["ratio"]) if ok else "—"
            saved = interval(r["saving"]) if ok else "—"
            lines.append(
                f"| {a.PLATFORMS[k]} | {a.NAMES[x]} / {a.NAMES[y]} "
                f"| {ratio} | {saved} | {r['decision']} |"
            )
    lines += [
        "",
        f"### Repeat check for {a.CLOCKS[clock].lower()}",
        "",
        "Each method runs twice per round in fresh processes. Divide its primary",
        "time by its repeat time. The entire 95% interval must land inside",
        "[0.95, 1.05] for **both** methods in the pair. Each other comparison",
        "is decided separately.",
        "",
        "| Platform | Method | Repeat ratio | Inside limits |",
        "|---|---|---:|---|",
    ]
    for k, d in results.items():
        for arm, values in d["clock"][clock]["checks"].items():
            flag = "Yes" if a.stable(values) else "**No**"
            lines.append(f"| {a.PLATFORMS[k]} | {a.NAMES[arm]} | {interval(values)} | {flag} |")
    return lines


def rss(results):
    lines = [
        "## Process memory",
        "",
        "The process high-water mark in MiB includes imports and setup.",
        "Read it immediately after the search. These values describe the six",
        "primary visits per method. A fresh process also runs each repeat.",
        "",
        "| Platform | Method | Median | Maximum |",
        "|---|---|---:|---:|",
    ]
    for k, d in results.items():
        for arm, label in a.NAMES.items():
            values = d["memory"][arm]
            lines.append(
                f"| {a.PLATFORMS[k]} | {label} | {values['median']:.2f} | {values['maximum']:.2f} |"
            )
    return lines


def evidence(results, records):
    lines = [
        "## Did the answer change?",
        "",
        "Every one of the 84 visits used 837 ZTF measurements, 6,535,967 trial",
        "periods and 13 durations. All returned fields, membership masks and peak",
        "indices matched the local Astropy result. They also reproduced the",
        "[previous results](../astropy8_cost/REPORT.md) for each platform.",
        "The inputs and bindings survived the calls, with no warnings. The",
        "Rust visits each dispatched once to one native worker.",
        "",
        "| Zero-based index | Period in days | Frequency steps from Table 1 | Inside eclipse |",
        "|---:|---:|---:|---:|",
    ]
    first = records["arm"]["result"]
    require(not verify.differences(first, records["apple"]["result"]), "both ARM outputs")
    require(verify.differences(first, verify.earlier("x86")) == ["transit_time"], "x86 difference")
    for peak in first["ties"]:
        lines.append(
            f"| {peak['index']:,} | {peak['days']:.12f} | {peak['steps']:.3f} | {first['inside']} |"
        )
    lines += [
        "",
        "Both peaks had exactly equal power and selected the same 15 observations.",
        "The first peak misses the one-step cutoff despite the matching answer",
        "from Astropy. The adjacent peak passes. We keep the first maximum.",
        "The two ARM64 hosts agreed with each other. Compared with the earlier",
        "x86-64 result, the `transit_time` array hash differs. Timing comparisons",
        "stay on the same host.",
        "",
        "### Differential tests before timing",
        "",
        "Each row covers one Astropy binary and one objective. A grid containing",
        "any undefined period must delegate. The valid subgrid is checked again.",
        "Defined counts include that subgrid. No-fit slots are never compared",
        "as numerical predictions. Both Astropy versions used the NEON code.",
        "Only the Astropy 8 likelihood call was timed.",
        "",
        "| Platform | Astropy | Objective | Grids | Defined periods | No fit | Delegated grids |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for k, d in results.items():
        for api, tests in d["tests"].items():
            version = records[k]["head"]["checks"][api]["astropy"]
            for name, row in tests.items():
                lines.append(
                    f"| {a.PLATFORMS[k]} | {version} | {name} | {row['cases']:,} | "
                    f"{row['compared']:,} | {row['no_fit']:,} | {row['delegated']:,} |"
                )
    return lines


def trace(results, records):
    manifest = json.loads((verify.HERE / "downloads.json").read_bytes())
    lines = [
        "## Where the numbers came from",
        "",
        f"[Measured source]({BASE}/tree/{verify.REVISION}) · "
        f"[Workflow run]({BASE}/actions/runs/{verify.RUN}) · "
        "[Download fingerprints](downloads.json) · [Plan](METHOD.md)",
        "",
        "CPython 3.12.16, NumPy 2.5.5, Astropy 8.0.3. Linux used one pinned",
        "logical CPU. macOS allowed the scheduler to move the process.",
        "Versions and build hashes are recorded in each journal header.",
        "Both Rastropy wheels report the same package version.",
        "Their wheel and extension digests distinguish them.",
        "",
    ]
    for k, d in results.items():
        job = manifest[k]["job"]
        h = records[k]["head"]
        lines.extend(
            [
                f"### {a.PLATFORMS[k]}",
                "",
                f"{d['processor']} · Kernel {d['kernel']} · "
                f"[Native job]({BASE}/actions/runs/{verify.RUN}/job/{job})",
                "",
                f"[Astropy 7 check]({k}/api7.json) · [Astropy 8 check]({k}/api8.json) · "
                f"[42 visits]({k}/journal.jsonl)",
                "",
                f"Measured from {h['started']} through {records[k]['tail']['finished']}.",
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation",
            "",
            "One unscored warm-up round and six scored rounds put each arm once in",
            "each position and each ordered pair once in neighboring positions in",
            "the scored rounds. The 10,000 matched resamples use seed 4172026.",
            "The very small number of rounds limits interval resolution. A stable",
            "ratio above 1.05 needs a lower endpoint above 1 to count as a gain.",
            "A stable ratio below 0.95 needs an upper endpoint below 1 to count",
            "as a loss. Other stable comparisons are inconclusive.",
            "",
            "This test covers one prepared, unweighted likelihood search on two",
            "hosted machines. Performance on weighted inputs, other chips, whole",
            "surveys and the Astropy 7 build remains a separate question. The",
            "[arithmetic proof](PROOF.md) concerns rejection of windows. The",
            "end-to-end comparisons establish empirical agreement on these inputs.",
            "See [the original data and credits](../keller-bls/README.md).",
        ]
    )
    return lines


def render(results, records):
    sections = [
        [
            "# An ARM64 eclipse search with three implementations",
            "",
            "[Compare the builds](README.md) · [All 84 timings](visits.csv) · "
            "[All 12 comparisons](estimates.csv)",
            "",
            "Astropy is the unmodified reference. The public preview is the",
            "[earlier wheel](../../releases/timeseries8-20261221-7e4200f/timeseries.txt).",
            "The NEON build uses the [ARM64 window filter](../../../rust/src/bls/unit/arm.rs).",
            "The grid and search settings are identical.",
        ],
        *(timings(results, clock) for clock in a.CLOCKS),
        rss(results),
        evidence(results, records),
        trace(results, records),
    ]
    return "\n\n".join("\n".join(lines) for lines in sections) + "\n"
