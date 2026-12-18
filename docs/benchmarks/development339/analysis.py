"""Reduce the paired measurements to one set of numbers for all three displays."""

import argparse
import json
from statistics import median

import numpy as np

from docs.benchmarks.development339.study import ARMS, HERE, sha
from docs.benchmarks.development340 import run as palomar

TYPES = ("medium", "large", "super")


def read(key):
    folder = palomar.HERE if key in TYPES else HERE
    path = folder / f"{key}.json"
    if sha(path) != json.loads((folder / "digests.json").read_bytes())[path.name]:
        raise ValueError(f"Check the source clocks for {key}")
    return json.loads(path.read_bytes())


TABLES = {
    "metadata": ("Unpack FITS cards", "4,527 cards · Kepler"),
    "quarter": ("Read 1 quarter", "1,639 rows · Kepler"),
    "eight": ("Read 8 quarters", "31,446 rows · Kepler"),
    "seventeen": ("Read 17 quarters", "69,302 rows · Kepler"),
    "sdss": ("Read SDSS DR12Q", "546,856 rows · quasars"),
}
KEPLER = {
    "elapsed_ns": ("Full notebook", "17 cells · 9 plots"),
    "cell-08": ("Load light curves", "Cell 8 · 17 files"),
    "search_cell_ns": ("Transit searches", "Cells 15 and 32"),
}
EXPORT = {
    "copy": "Header.copy()",
    "hdu": "CCDData.to_hdu()",
    "pipeline": "Read, write and verify",
}
NAMES = dict(zip(TYPES, ("1 frame", "6 frames", "14 frames"), strict=True))
TITLES = {
    "tables": "Kepler and SDSS · FITS",
    "kepler": "Kepler-69 · Lightkurve",
    **EXPORT,
}


def compare(values, seed):
    base = "stock"
    n = len(values[base])
    samples = np.random.default_rng(seed).integers(n, size=(10000, n))

    def ratio(a, b):
        r = np.asarray(values[a]) / values[b]
        low, high = np.percentile(np.median(r[samples], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(r), low, high)))

    repeat = ratio(base, "control")
    stable = 0.95 <= repeat[1] <= repeat[2] <= 1.05

    def decision(data):
        if not stable:
            return "Unstable"
        mid, lo, hi = data
        if mid > 1.05 and lo > 1:
            return "Faster"
        if mid < 0.95 and hi < 1:
            return "Slower"
        return "Inconclusive"

    speed = ratio(base, "current")
    extra = ratio("previous", "current")
    return dict(
        times=[median(v) / 1e9 for v in values.values()],
        control=repeat,
        stable=stable,
        stock=speed,
        extra=extra,
        decision=decision(speed),
        incremental=decision(extra),
    )


def panels(export):
    panels = {name: [] for name in (EXPORT if export else ("tables", "kepler"))}
    for key in TYPES if export else ("tables", "kepler"):
        data = read(key)
        groups = [{v["arm"]: v for v in g} if export else g["samples"] for g in data["rounds"][1:]]
        for task in EXPORT if export else TABLES if key == "tables" else KEPLER:
            wall, cpu, rss = {}, [], []
            for arm in ARMS:
                visits = [g[arm] for g in groups]
                if key == "kepler":
                    wall[arm] = [
                        v["cell_wall_ns"][task] if task == "cell-08" else v[task] for v in visits
                    ]
                else:
                    rows = [v["tasks" if export else "rows"][task] for v in visits]
                    count = rows[0]["count"] if export else 1
                    wall[arm] = [v["wall"] / count for v in rows]
                    cpu.append(median(v["cpu"] for v in rows) / count / 1e9)
                    rss.append(max(v["rss"] for v in visits) / 1024)
            if export:
                label = NAMES[key], f"{len(palomar.lfc.TIERS[key]) * 8586240:,} pixels · Palomar"
            else:
                label = (TABLES if key == "tables" else KEPLER)[task]
            item = compare(wall, 3402026 if export else 2782026)
            panels[task if export else key].append(
                dict(name=label[0], detail=label[1], cpu=cpu, rss=rss, **item)
            )
    return panels


def interval(r):
    return f"{r[0]:.3f} [{r[1]:.3f}, {r[2]:.3f}]"


def report(export):
    keys = TYPES if export else ("tables", "kepler")
    data = read(keys[0])
    url = "https://github.com/BowangLan/rastropy"
    ref = data["host"]["revision"]
    run = data["job"] if export else read("kepler")["job"]
    label = "Hosted run" if export else "Hosted notebook"
    lines = [
        "# Palomar CCD measurements" if export else "# FITS table and notebook measurements",
        "",
        f"[Source {ref[:7]}]({url}/tree/{ref}) · "
        f"[{label} {run}]({url}/actions/runs/{run}) · "
        "[Method](METHOD.md) · [SHA-256](digests.json)",
        "",
        "Ratios use the median of paired times with a 95% bootstrap interval.",
        "Values above one favor Current. An unstable stock repeat rules out a",
        "speed claim for both comparisons. See the method for decision thresholds.",
        "",
        "Clocks show medians in **milliseconds**. Values in each group follow",
        "the order **stock / control / previous / current**. The last column",
        "gives the highest observed process RSS in MiB across measured rounds,",
        "including other tasks and verification.",
        "",
    ]
    if not export:
        lines.extend(
            [
                "Tables used verified local files after the hosted download timed out",
                "before any table timing. The notebook ran on GitHub and records wall time only.",
                "",
            ]
        )
    for key in keys:
        data = read(key)
        lines.append(
            f"* [{key}.json]({key}.json) · {data['host']['model']} · "
            f"{len(data['rounds']) - 1} measured rounds and one warmup"
        )
    for panel, records in panels(export).items():
        lines.extend(
            [
                "",
                f"## {TITLES[panel]}",
                "",
                "| Task | Stock / current | Decision | Previous / current | "
                "Increment | Stock / control |",
                "| --- | ---: | --- | ---: | --- | ---: |",
            ]
        )
        for v in records:
            lines.append(
                f"| {v['name']} | {interval(v['stock'])} | {v['decision']} | "
                f"{interval(v['extra'])} | {v['incremental']} | "
                f"{interval(v['control'])} |"
            )
        lines.extend(
            ["", "| Task | Wall (ms) | CPU (ms) | RSS (MiB) |", "| --- | ---: | ---: | ---: |"]
        )
        for v in records:

            def group(key, item=v):
                return (
                    " / ".join(f"{t:.1f}" if key == "rss" else f"{1000 * t:.4f}" for t in item[key])
                    or "—"
                )

            lines.append(f"| {v['name']} | {group('times')} | {group('cpu')} | {group('rss')} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for export, folder in ((True, palomar.HERE), (False, HERE)):
        file = folder / "REPORT.md"
        body = report(export)
        if not check:
            file.write_text(body)
        elif file.read_text() != body:
            raise SystemExit(f"Refresh {file}")
