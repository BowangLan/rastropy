"""Compare each installation to a new run from the public URL on the same platform."""

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import graphic, installed, results
from docs.benchmarks.development275.schedule import require

URL = "https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local"


def compare(before, after, method, clock):
    require(len(before) == 18 and before.keys() == after.keys(), "same builds")
    counts = []
    for group in (before, after):
        counts.append(
            {
                key
                for key, report in group.items()
                if report["methods"][method]["summary"][clock]["status"] == "faster"
            }
        )
    a, b = counts
    return len(a), len(b), len(a & b), len(a - b), len(b - a), 18 - len(a | b)


def comparison(before, after):
    rows = [
        "| Method | Clock | Wheel check | Download | Both | Check only | Download only | Neither |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for method, label in graphic.TITLES.items():
        for clock, name in (("cpu", "CPU"), ("wall", "Elapsed")):
            values = compare(before, after, method, clock)
            rows.append(f"| {label} | {name} | " + " | ".join(map(str, values)) + " |")
    return "\n".join(rows)


def individual(before, after):
    rows = [
        "| Platform | Python | Astropy | Blocks at build | Fresh | Eclipse at build | Fresh |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for host, (tag, *_) in c.base.HOSTS.items():
        for edition, version in c.base.REFERENCE.items():
            job = f"demo-{edition}-{host}"
            for py in c.base.PYTHONS:
                key = c.stem(edition, host, py)
                labels = [
                    graphic.label(data[key]["methods"][method]["summary"]["cpu"])
                    for method in graphic.TITLES
                    for data in (before, after)
                ]
                rows.append(
                    f"| [{graphic.LABELS[tag]}]({job}/{py}.json) | {py} | {version} | "
                    + " | ".join(labels)
                    + " |"
                )
    return "\n".join(rows)


def explain(before, after):
    blocks = compare(before, after, "blocks", "cpu")
    eclipse = compare(before, after, "eclipse", "cpu")
    canceled = f"{c.base.REPO}/actions/runs/{installed.RUN}/job/156907761516"
    return f"""# Did the timing advantage repeat after a fresh install?

We downloaded the two [previews](../../../wheels.md) and ran the
[same offline demo](../README.md) with the Astropy beside each
installation. All **18 downloads** matched their local Astropy
and the corresponding [wheel check](../v2/README.md). CPU speedups
repeated for **{blocks[2]} of 18** builds on Bayesian Blocks and
**{eclipse[2]} of 18** on the eclipse search.

[Open the comparison offline]({URL}/installations.html) by saving
the file and selecting **Fresh install**. Use **Wheel check** for the
same binary on its build machine. Change **CPU time** to **Elapsed**
to compare both clocks. The timing checks are applied separately on
each machine. The two results can differ with hardware and load.

## How many installations were faster?

{comparison(before, after)}

Each count uses the same 18 combinations of Python, platform and
Astropy edition. The columns show where a speedup passed the
[repeat and interval checks](../METHOD.md). A failed repeat check
leaves the ratio unknown. We keep both measurements even if they disagree.

## Which comparisons held up?

Each number compares Astropy with Rastropy on the **same machine**.
We report the median of eight paired ratios. Noisy means a repeat
control exceeded the allowed range. The [download CSV](results.csv)
and [build CSV](../v2/results.csv) include the actual times and both
repeat intervals, including the noisy runs.

{individual(before, after)}

This is a timing check on one known binary with identical inputs.
The eclipse grid covers a window of 8,193 periods around a published
period. It does not estimate how many systems a blind search can find.

## What did a clean install reproduce?

Six [jobs]({c.base.REPO}/actions/runs/{installed.RUN}) each installed
the three Python versions from the public requirements file. The
[workflow]({c.base.REPO}/blob/{installed.REVISION}/.github/workflows/installed-demo.yml)
checked the three release manifests against Git, the URL and wheel hash,
and every installed file from the wheel except the installer-rewritten
`RECORD`. The matching native extension and Astropy reference hashes
are in the reports listed in the [index](records.json). Interpreter patch versions may differ.

GitHub canceled the first [macOS job for Astropy 7]({canceled})
in the queue. No runner was assigned and no step started. We requested
another runner for that job alone and kept the other five original
measurements, including all inconclusive results.

Each job ran `doctor --probe` and the demo with acceleration on and off.
With Rust available the two demo calls ran in Rust. With
`RASTROPY_DISABLE_ACCELERATION=1` the diagnostic reported no native
calls. Both demo answers still matched, the demo exited with code 3
and skipped timing, and `demo --check` verified each saved chart and
returned zero. Compare the 33 boundaries, eight periodogram vectors,
winning trial and 11 in-eclipse observations **on the same platform**.
The [rounding check](../README.md) explains why a fitted time may differ
between processor families.

Recheck the public records offline from a checkout with the project
environment installed.

```sh
uv run --locked --no-sync python -m docs.benchmarks.demo_local.installed
uv run --locked --no-sync python -m docs.benchmarks.demo_local.report --check
```
""".encode()


def files(before, after, rows):
    return {
        "public/README.md": explain(before, after),
        "public/results.csv": results.timeline(rows),
    }
