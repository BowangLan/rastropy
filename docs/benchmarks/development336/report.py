"""Reconstruct the complete SDSS indexed-selection comparison from raw clocks."""

import argparse
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development335 import report as previous
from docs.benchmarks.development336.measure import ARMS, FILES, HOSTS, ROUNDS, SEED, SIZES, schedule

HERE = Path(__file__).resolve().parent
REVISION = "fa6c3e7c4f61132df425d05dd0fa69ed4aaf5d71"
RUN = "50312059564"
TASKS = {
    "positions": "Look up names",
    "gather": "Gather rows",
    "selection": "Select by name",
    "fits job": "FITS to FITS",
}
LOOKUP = ("src/rastropy/table/_lookup.py", "rust/src/index_lookup.rs")


def validate(slot, doc, old):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "host or size")
    base = doc["tiers"]["medium"]["info"]
    for size, data in doc["tiers"].items():
        info = data["info"]
        ref = old[size]
        require(info["revision"] == REVISION and info["job"] == RUN, "measurement identity")
        require(info["sources"].keys() == set(FILES), "source set")
        require(all(map(digest, [info["native"], *info["sources"].values()])), "digest")
        require(all(info["sources"][k] == ref["info"]["sources"][k] for k in LOOKUP), "lookup")
        require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "host")
        require(
            all(info[k] == base[k] for k in ("native", "sources", "cpus", "model", "platform")),
            "same job",
        )
        require(
            all(
                info[k] == ref["info"][k]
                for k in (
                    "python",
                    "astropy",
                    "numpy",
                    "requests",
                    "size",
                    "rows",
                    "source_fits",
                    "inputs",
                    "schedule",
                )
            ),
            "same inputs and versions",
        )
        expected = schedule(slot, size)
        require(len(data["rounds"]) == len(expected) == ROUNDS + 1, "rounds")
        reference = ref["rounds"][0][0]["observed"]
        peak = 1
        for i, (order, group) in enumerate(zip(expected, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in group) == order, "order")
            for v in group:
                arm = v["arm"]
                require(v["observed"] == reference, "lookup study reference")
                routes = {}
                if i == 0 and arm in ("lookup", "manual", "rust"):
                    routes["table.index_lookup|rust|ascii"] = 1
                    if arm == "rust":
                        routes["table.gather|rust|positions"] = 1
                require(v["routes"] == routes, "traced dispatch")
                counts = {}
                if arm in ("manual", "rust"):
                    counts = dict(
                        accepted=1,
                        native_attempts=1,
                        rows=SIZES[size],
                        gather_rows=SIZES[size],
                        column_gathers=0,
                    )
                    if arm == "rust":
                        counts["list_gathers"] = 1
                require(v["relabel"] == counts, "slicing")
                require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "peak RSS")
                peak = v["peak_kib"]
                ns = v["ns"]
                require(
                    ns.keys() == {"positions", "selection", "fits job"}
                    and all(
                        len(pair) == 2 and all(type(t) is int and t > 0 for t in pair)
                        for pair in ns.values()
                    ),
                    "clocks",
                )
                require(
                    all(
                        ns["positions"][c] < ns["selection"][c] < ns["fits job"][c] for c in (0, 1)
                    ),
                    "nested clocks",
                )


def load(history=False):
    pins = json.loads((HERE / "hosts.json").read_bytes())
    require(pins.keys() == {f"host{i}.json" for i in range(HOSTS)}, "job count")
    old = previous.load(history)[0]
    jobs = []
    for i in range(HOSTS):
        path = HERE / f"host{i}.json"
        require(sha(path) == pins[path.name], "host record")
        doc = json.loads(path.read_bytes())
        validate(i, doc, old)
        jobs.append(doc["tiers"])
    sources = jobs[0]["medium"]["info"]["sources"]
    require(all(j["medium"]["info"]["sources"] == sources for j in jobs), "same sources")
    if history:
        check_git(sources, REVISION)
    return jobs


def timings(jobs, size, key, clock=0):
    def ns(row):
        times = row["ns"]
        if key == "gather":
            return times["selection"][clock] - times["positions"][clock]
        return times[key][clock]

    return np.array(
        [
            [
                [ns(next(v for v in group if v["arm"] == arm)) for arm in ARMS]
                for group in job[size]["rounds"][1:]
            ]
            for job in jobs
        ]
    )


def metrics(samples, key):
    require(samples.shape == (HOSTS, ROUNDS, len(ARMS)), "all visits")
    stock, repeat, lookup, manual, rust = np.moveaxis(samples, -1, 0)
    draws = np.random.default_rng(SEED).integers(ROUNDS, size=(10000, HOSTS, ROUNDS))

    def ratio(values):
        picked = np.take_along_axis(values[None, ...], draws, axis=2)
        bounds = np.percentile(np.median(picked, axis=(1, 2)), [2.5, 97.5]).tolist()
        return [float(np.median(values)), *bounds]

    control = ratio(stock / repeat)
    stable = 0.95 <= control[1] <= control[2] <= 1.05
    a, b, c = [
        ratio(reference / rust) if stable else [None] * 3 for reference in (stock, lookup, manual)
    ]
    return dict(
        label=TASKS[key],
        operation=key,
        stable=stable,
        control=control,
        ratio=a[0],
        low=a[1],
        high=a[2],
        additional=b,
        manual_ratio=c,
        note="" if stable else "Noisy repeat",
        **{
            name: float(np.median(values) / 1e6)
            for name, values in zip(
                ("stock", "repeat", "previous", "baseline", "scoped"),
                (stock, repeat, lookup, manual, rust),
                strict=True,
            )
        },
    )


def rows(jobs, size, clock=0):
    return [metrics(timings(jobs, size, key, clock), key) for key in TASKS]


def verdict(estimate):
    median, low, high = estimate
    if median is None:
        return "Unstable"
    if median > 1.05 and low > 1:
        return "Faster"
    if median < 0.95 and high < 1:
        return "Slower"
    return "Inconclusive"


def interval(estimate):
    median, low, high = estimate
    if median is None:
        return "—"
    return f"{median:.3f}× [{low:.3f}, {high:.3f}]"


def results(jobs):
    print(f"""# SDSS name selection and row gathering

[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Method](METHOD.md) · [Parity and assumptions](PROOF.md)

All times are medians in milliseconds. Lookup uses only the previous
name-search scope. Manual also converts the position list to an array
and enables the array relabeler. Rastropy takes the original list.
The lookup and gather times are parts of selection. The FITS job also
reads the table, builds the index and writes the file.

Speedups are medians of 40 paired ratios with 95% intervals conditional
on these four hosts. A ratio above one favors the last column of times.
The control measures stock against a second stock run. A failed control
suppresses all speedups for that task. Decisions follow the same order
as the three ratios. The manual comparison uses edited caller code.
""")
    for clock, label in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {label} time

| Rows | Task | Stock | Repeat | Lookup | Manual | Rastropy | Stock / repeat |
|---:|---|---:|---:|---:|---:|---:|---|""")
        ratios = []
        for size, n in SIZES.items():
            for m in rows(jobs, size, clock):
                times = " | ".join(
                    f"{m[k]:.3f}" for k in ("stock", "repeat", "previous", "baseline", "scoped")
                )
                title = f"| {n:,} | {m['label']} |"
                print(f"{title} {times} | {interval(m['control'])} |")
                est = ([m["ratio"], m["low"], m["high"]], m["additional"], m["manual_ratio"])
                ratios.append(
                    title
                    + " "
                    + " | ".join(map(interval, est))
                    + " | "
                    + " / ".join(map(verdict, est))
                    + " |"
                )
        print("""
| Rows | Task | Stock / Rastropy | Lookup / Rastropy | Manual / Rastropy | Decisions |
|---:|---|---|---|---|---|""")
        print(*ratios, sep="\n", end="\n\n")
    print("""## Host measurements

Each entry gives median elapsed milliseconds for stock, repeat, lookup,
manual and Rastropy in that order. Peak RSS is the high-water mark in MiB
across all five configurations in that process, including validation.

| Host | Rows | Gather rows | FITS job | Peak MiB |
|---|---:|---|---|---:|""")
    for i, job in enumerate(jobs):
        model = job["medium"]["info"]["model"]
        for size, n in SIZES.items():
            cells = []
            for k in ("gather", "fits job"):
                medians = np.median(timings(jobs, size, k)[i], axis=0) / 1e6
                cells.append(" / ".join(f"{v:.2f}" for v in medians))
            peak = job[size]["rounds"][-1][-1]["peak_kib"] / 1024
            print(f"| [{i}](host{i}.json) {model} | {n:,} | {' | '.join(cells)} | {peak:.1f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
