"""Write the measured wheel comparison, linking the timings and their test jobs."""

import argparse
from collections import Counter

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import graphic, installed, matrix, release, repeat, results
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest

URL = "https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local"
EXAMPLE = results.EXAMPLE
BUILD = f"{c.base.REPO}/actions/runs/{c.BALANCED.ids[7]}/job"
BUILD8 = f"{c.base.REPO}/actions/runs/{c.BALANCED.ids[8]}/job"


def ratio(value):
    if value["ratio"] is None:
        return "Withheld"
    mid, lo, hi = value["ratio"]
    return f"**{mid:.2f}×** ({lo:.2f}–{hi:.2f})"


def census(observations, method, clock):
    counts = Counter(
        d["methods"][method]["summary"][clock]["status"] for d in observations.values()
    )
    require(set(counts) <= set(graphic.STYLE) and counts.total() == 18, "complete sample")
    return counts


def example(reports):
    rows = [
        "| Method | Astropy | Rastropy | Speedup and 95% interval |",
        "|---|---:|---:|---:|",
    ]
    for method, title in graphic.TITLES.items():
        item = reports[EXAMPLE]["methods"][method]["summary"]["cpu"]
        t = item["ms"]
        rows.append(f"| {title} | {t['astropy']:.3f} ms | {t['rastropy']:.4f} ms | {ratio(item)} |")
    return "\n".join(rows)


def details(builds):
    lines = [
        "| System | Python | Astropy | Blocks | Eclipse | Tests | Native SHA-256 prefix |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for host, (tag, *_) in c.base.HOSTS.items():
        for v, version in c.base.REFERENCE.items():
            for py in c.base.PYTHONS:
                key = c.stem(v, host, py)
                entry, _, report = builds[v][key]
                a, b = (
                    graphic.label(report["methods"][m]["summary"]["cpu"]) for m in graphic.TITLES
                )
                job = f"{c.base.REPO}/actions/runs/{entry['run']}/job/{entry['id']}"
                lines.append(
                    f"| [{graphic.LABELS[tag]}]({key}/demo.json) | {py} | {version} | {a} | {b} "
                    f"| [{entry['passed']:,}]({job}) "
                    f"| [`{entry['native'][:16]}`]({key}/routes.json) |"
                )
    return "\n".join(lines)


def counts(first, builds):
    rows = [
        "| Method | Clock | Stable before | Stable now | Faster | Slower | Unclear | Noisy |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for method, title in graphic.TITLES.items():
        for clock, label in [("cpu", "CPU"), ("wall", "Elapsed")]:
            before = census(first, method, clock)
            after = census(builds, method, clock)
            rows.append(
                f"| {title} | {label} | {18 - before['noisy']}/18 | {18 - after['noisy']}/18 "
                f"| {after['faster']} | {after['slower']} | {after['inconclusive']} "
                f"| {after['noisy']} |"
            )
    return "\n".join(rows)


def summary(first, builds, entries):
    for k, record in builds.items():
        for method in graphic.TITLES:
            prior = first[k]["methods"][method]["answer"]
            require(canonical(prior) == canonical(record["methods"][method]["answer"]), "answers")
    blocks = census(builds, "blocks", "cpu")
    peak = census(builds, "eclipse", "cpu")
    return f"""# How fast were the two calls on each wheel?

On **{blocks["faster"]} of 18** installations Rastropy was measurably
faster at finding changes with Bayesian Blocks. On **{peak["faster"]} of 18**
it was faster at searching for an eclipse with `BoxLeastSquares.power`.
These are CPU comparisons on 897 ZTF detections of **one known binary**.
Each job used one wheel and the Astropy installed next to it.
All 18 pairs matched on 33 boundaries, all eight periodogram arrays,
the winning trial and the same 11 in-eclipse detections.

<picture>
  <source media="(max-width: 640px)" srcset="cpu-mobile.svg">
  <img src="cpu.svg" alt="Median CPU speedups on 18 installations, tabulated below.">
</picture>

[Save the interactive chart]({URL}/installations.html) and open it locally.
Choose a platform, Python, Astropy and measurement. Select **Elapsed** to
see wall time. Expand either comparison to inspect the code and all rounds.
The [CSV](results.csv) retains all times and both repeat intervals, even
when the repeat measurements are too noisy to report a ratio.

Select **Fresh install** to see how each [downloaded wheel](../public/README.md)
performed on another machine. **Wheel check** shows this build comparison.
**First schedule** shows the earlier measurements before balancing the order.

## One installation

The default chart shows Linux x86-64 with Python 3.12 and Astropy 7.2.4.
These are medians per call. The speedup is the median of eight paired
ratios, so dividing two columns may give a different number.

{example(builds)}

This is a short timing exercise around an eclipse at a **known period**.
The [blind search on 33 stars](../../bls_screen/README.md) uses
both complete period bands and tests recovery against published values.

## Did the timing checks pass?

{counts(first, builds)}

The first two counts show how often the **two** repeat intervals
stayed inside 0.95–1.05. The last four columns classify every run on
the new schedule. A noisy run still has times and a checked answer.
An unclear result passes the repeat checks but misses the
[threshold for a direction](../README.md#timing-and-verification).

The [first schedule](../v1/README.md) gave each short Blocks visit
different neighboring calls. The [revised schedule](../METHOD.md)
uses four times as many timed visits, with every predecessor represented
in every round. Both use eight rounds. We kept the eclipse schedule
unchanged. Different machines, loads and builds can also affect the
results. There is no estimate here of a causal effect of scheduling,
a solver improvement between builds or performance on all stars.

## Find your installation

The system links point to the raw timings, machine and answers.
Test counts link to the build jobs. Compare the native prefix with
`rastropy doctor --probe` and follow its link for the full digest
and fallback checks. The [registry](records.json) also identifies
every archive, wheel, native extension and Python patch version
through its linked records. [Astropy 7](../../../releases/{release.TAGS[7]}/builds.json)
and [Astropy 8](../../../releases/{release.TAGS[8]}/builds.json)
have separate distributions.

{details(entries)}

GitHub could not allocate machines for two Apple Silicon jobs,
[Python 3.11 with Astropy 7]({BUILD}/156826856037) and
[Python 3.13 with Astropy 8]({BUILD8}/156826967359).
Both jobs ran zero steps. We requested the same two builds again.
GitHub listed the other jobs again under new identifiers. We matched
their runner names, timestamps and steps, and counted each original
measurement once. We retained noisy results.

## Verification and limits

The [replay](../results.py) checks all 18 records against a local
Astropy 7.2.4 reference on x86-64 and a reconstruction of ARM
rounding. With the same input, 1,450 of 8,193 transit centers
differed across architectures by at most 2⁻⁵⁷ day. Recomputing
897 memberships per differing center changed none of the 1,300,650
decisions. See the [counts](rounding.json). Agreement with the
installed reference and between schedules is empirical. It does not
imply bit-identical floating-point results across architectures.

Run these commands from the repository on Linux x86-64 with the
[locked environment](../../../../README.md#install-with-uv) and
the `timeseries` extra. The first command checks the download
manifests offline. The second reconstructs both timing schedules
and the third reproduces this page and the charts.

```sh
uv run --locked --no-sync python -m docs.benchmarks.demo_local.release check
uv run --locked --no-sync python -m docs.benchmarks.demo_local.results --check
uv run --locked --no-sync python -m docs.benchmarks.demo_local.report --check
```
""".encode()


def artifacts():
    entries = release.read()
    public, rows = installed.read(entries)
    samples = {
        "build": {k: item[2] for e in entries.values() for k, item in e.items()},
        "public": public,
        "first": matrix.observations(c.ORIGINAL),
    }
    builds = samples["build"]
    return {
        "installations.html": matrix.page(samples),
        "v2/cpu.svg": graphic.figure(builds),
        "v2/cpu-mobile.svg": graphic.figure(builds, mobile=True),
        "v2/README.md": summary(samples["first"], builds, entries),
        **repeat.files(builds, public, rows),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    for name, raw in artifacts().items():
        c.write(c.HERE / name, raw, check=args.check)
        print(name, len(raw), digest(raw))
