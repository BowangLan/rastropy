"""Check the SDSS name index archive and reproduce paired, within-host estimates."""

import argparse
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345.report import interval, verdict
from docs.benchmarks.development347.report import timings, valid
from docs.benchmarks.development349 import report as prior
from docs.benchmarks.development350.measure import (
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
REVISION = "ae8c2b0e8cb72ab9b0418dab28b601baccf8a747"
RUN = "50382950369"
TASKS = prior.TASKS
# State after opening the prior g-band output as packed FITS columns.
REOPENED = "15051704cda40e9dd611b98139b9bff95b0475daf0e5549ba4a51cb2053f1a22"


def case_label(size):
    order = "redshift" if size == "redshift" else "catalog"
    return f"{SIZES[size]:,} ({order})"


def validate(slot, doc, old):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "slot and tiers")
    root = doc["tiers"]["medium"]["info"]
    for size, n in SIZES.items():
        data = doc["tiers"][size]
        info = data["info"]
        ref = old["large" if size == "redshift" else size]
        expected = ref["rounds"][0][0]["observed"]
        require(expected["fits"] == ORACLE[size], "independent record hash")
        source = ref["info"]["source_fits"]
        if size == "redshift":
            source = expected["fits"]
            expected = dict(expected, input=[REOPENED, *expected["output"][1:]])
        require(
            info["source_fits"] == source and info["rows"] == n and info["size"] == size, "input"
        )
        require(info["requests"] == ref["info"]["requests"], "target count")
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
        tasks = tuple(TASKS)
        peak = 1
        for i, (arms, visits) in enumerate(zip(order, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in visits) == arms, "order")
            for v in visits:
                arm = v["arm"]
                require(v["observed"] == expected, "output, positions or index state")
                counts = {}
                routes = {}
                if arm in ("rust", "previous"):
                    counts = ref["rounds"][0][-1]["relabel"]
                    if not i:
                        routes.update(ref["rounds"][0][-1]["routes"])
                        if arm == "rust" and size != "redshift":
                            routes["column.argsort|rust|bytes"] = 1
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
        tasks = TASKS
    return [metrics(timings(jobs, size, task, clock), task) for task in tasks]


def results(jobs):
    print(f"""# Building an SDSS name index and retrieving every quasar

[Source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Stock and Repeat run Astropy. Prior and Current use the same Rust
FITS reader, row selection and writer. Current alone enables stable
byte sorting for Table.add_index. In the redshift case this scope
delegates to Astropy. The two 105,783-row jobs use the same names
and measurements in different input orders.

Times are median milliseconds. Ratios are medians of 32 pairs, with
95% intervals from resampling rounds within four fixed hosts. A control
interval outside 0.95–1.05 suppresses both speedups for that row.
""")
    for clock, label in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {label} time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|""")
        gains = []
        for size in SIZES:
            for m in rows(jobs, size, clock):
                title = f"| {case_label(size)} | {m['label']} |"
                ms = " | ".join(f"{m[k]:.3f}" for k in ("stock", "repeat", "previous", "scoped"))
                mid, low, high = m["control"]
                print(title, ms, "|", f"{mid:.5f}× [{low:.5f}, {high:.5f}]", "|")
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
preparation, all arms and verification. The last two columns show the
median paired speedup for this host and the count of rounds above 100×.
These are descriptive checks of variation across hosts.

| Host | Rows | Stock | Repeat | Prior | Current | Peak MiB | Stock / Current | Above 100× |
|---|---:|---:|---:|---:|---:|---:|---:|---:|""")
    for i, job in enumerate(jobs):
        for size in SIZES:
            tier = job[size]
            peak = tier["rounds"][-1][-1]["peak_kib"] / 1024
            raw = timings([job], size, "fits job")[0]
            times = np.median(raw, axis=0) / 1e6
            ratios = raw[:, 0] / raw[:, 3]
            print(
                f"| [{i}](host{i}.json) {tier['info']['model']} | {case_label(size)} |",
                " | ".join(f"{t:.3f}" for t in times),
                f"| {peak:.1f} | {np.median(ratios):.2f}× | {sum(ratios > 100)} / {len(ratios)} |",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
