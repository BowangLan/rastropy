"""Check the SDSS FITS I/O archive and reproduce paired, within-host estimates."""

import argparse
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345.report import interval, verdict
from docs.benchmarks.development347.report import timings, valid
from docs.benchmarks.development348 import report as prior
from docs.benchmarks.development349.measure import (
    ARMS,
    FILES,
    HOSTS,
    ORACLE,
    ROUNDS,
    SEED,
    SIZES,
    schedule,
)

HERE = Path(__file__).resolve().parent
REVISION = "901385d2516a529ca06146e35954ee4cfa1e6ae3"
RUN = "50378364211"
TASKS = prior.TASKS
IO = ("read", "write", "fits job")


def validate(slot, doc, old):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "slot and tiers")
    root = doc["tiers"]["medium"]["info"]
    for size, n in SIZES.items():
        data = doc["tiers"][size]
        stress = size == "stress"
        info = data["info"]
        ref = old["super" if stress else size]
        expected = ORACLE["stress"] if stress else ref["rounds"][0][0]["observed"]
        if not stress:
            require(expected["fits"] == ORACLE[size], "independent record hash")
        source = expected["fits"] if stress else ref["info"]["source_fits"]
        require(
            info["source_fits"] == source and info["rows"] == n and info["size"] == size, "input"
        )
        require(info["requests"] == (0 if stress else ref["info"]["requests"]), "target count")
        require(info["revision"] == REVISION and info["job"] == RUN, "source revision")
        require(info["sources"].keys() == set(FILES), "source set")
        require(all(map(digest, [info["native"], *info["sources"].values()])), "digest")
        require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "host")
        for key in ("native", "platform", "model", "cpus", "sources"):
            require(info[key] == root[key], "same host")
        for key in ("astropy", "numpy", "python", "schedule", "inputs"):
            require(info[key] == ref["info"][key], "same dependencies and catalog")
        order = schedule(slot, size)
        require(len(data["rounds"]) == len(order) == ROUNDS + 1, "rounds")
        for start in (1, 5):
            block = order[start : start + 4]
            require(all(set(c) == set(ARMS) for c in zip(*block, strict=True)), "positions")
            require(
                len({pair for row in block for pair in zip(row, row[1:])}) == 12, "predecessors"
            )
        tasks = IO if stress else tuple(TASKS)
        peak = 1
        for i, (arms, visits) in enumerate(zip(order, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in visits) == arms, "order")
            for v in visits:
                arm = v["arm"]
                require(v["observed"] == expected, "output, positions or index state")
                counts = {}
                routes = {}
                if arm in ("rust", "previous"):
                    if not stress:
                        counts = ref["rounds"][0][-1]["relabel"]
                    if not i:
                        if not stress:
                            routes.update(ref["rounds"][0][-1]["routes"])
                        routes["fits.table_write|rust|fixed"] = 1
                        if arm == "rust":
                            routes["fits.table_release|python|parent"] = 1
                            routes["fits.table_read|rust|complete"] = 1
                require(v["routes"] == routes and v["relabel"] == counts, "active routes")
                require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "RSS")
                peak = v["peak_kib"]
                ns = v["ns"]
                require(ns.keys() == set(tasks) and all(map(valid, ns.values())), "clocks")
                for clock in (0, 1):
                    require(
                        sum(ns[k][clock] for k in tasks[:-1]) < ns["fits job"][clock],
                        "nested clocks",
                    )


def load(history=False):
    pins = json.loads((HERE / "hosts.json").read_bytes())
    require(pins.keys() == {f"host{i}.json" for i in range(HOSTS)}, "job count")
    old = prior.load(history)[0]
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


def metrics(times, task):
    hosts, count, arms = times.shape
    require(hosts == HOSTS and (count, arms) == (ROUNDS, 4), "all rounds")
    draws = np.random.default_rng(SEED).integers(count, size=(10000, hosts, count))

    def interval(values):
        selected = np.take_along_axis(values[None, ...], draws, axis=2)
        ci = np.percentile(np.median(selected, axis=(1, 2)), [2.5, 97.5])
        return [float(np.median(values)), *ci.tolist()]

    stock, repeat, prior, rust = np.moveaxis(times, -1, 0)
    control = interval(stock / repeat)
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def gain(a):
        return interval(a / rust) if stable else [None] * 3

    ratio, low, high = gain(stock)
    return dict(
        operation=task,
        label=TASKS[task],
        control=control,
        stable=stable,
        note="" if stable else "Noisy repeat",
        ratio=ratio,
        low=low,
        high=high,
        additional=gain(prior),
        stock=float(np.median(stock) / 1e6),
        repeat=float(np.median(repeat) / 1e6),
        previous=float(np.median(prior) / 1e6),
        scoped=float(np.median(rust) / 1e6),
    )


def rows(jobs, size, clock=0, tasks=None):
    if tasks is None:
        tasks = IO if size == "stress" else TASKS
    return [metrics(timings(jobs, size, task, clock), task) for task in tasks]


def results(jobs):
    print(f"""# FITS input and output in the SDSS catalog job

[Source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Stock and Repeat are Astropy. Prior and Current use the same Rust row
lookup, slicing and FITS packing. Current also checks for empty masks
and avoids duplicate field copies on release. The 4,231,320-row case
only reads and rewrites the file. All other jobs include indexing and
selection by name.

Times are median milliseconds. Ratios are medians of 32 pairs, with
95% intervals from resampling rounds within four fixed hosts. A control
interval outside 0.95–1.05 suppresses both speedups for that row.
""")
    for clock, label in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {label} time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|""")
        gains = []
        for size, n in SIZES.items():
            for m in rows(jobs, size, clock):
                title = f"| {n:,} | {m['label']} |"
                ms = " | ".join(f"{m[k]:.3f}" for k in ("stock", "repeat", "previous", "scoped"))
                print(title, ms, "|", interval(m["control"]), "|")
                pairs = [[m["ratio"], m["low"], m["high"]], m["additional"]]
                gains.append(
                    title
                    + " "
                    + " | ".join(map(interval, pairs))
                    + " | "
                    + " / ".join(map(verdict, pairs))
                    + " |"
                )
        print("""
| Rows | Stage | Stock / Current | Prior / Current | Verdicts |
|---:|---|---|---|---|""")
        print(*gains, sep="\n", end="\n\n")
    print("""## Host medians

Elapsed milliseconds for the full job. Peak process RSS includes input
preparation, all arms and verification.

| Host | Rows | Stock | Repeat | Prior | Current | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|""")
    for i, job in enumerate(jobs):
        for size, n in SIZES.items():
            tier = job[size]
            peak = tier["rounds"][-1][-1]["peak_kib"] / 1024
            times = np.median(timings([job], size, "fits job")[0], axis=0) / 1e6
            print(
                f"| [{i}](host{i}.json) {tier['info']['model']} | {n:,} |",
                " | ".join(f"{t:.3f}" for t in times),
                f"| {peak:.1f} |",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
