"""Reconstruct the SDSS Table.loc and end-to-end comparisons from raw clocks."""

import argparse
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345.report import interval, verdict
from docs.benchmarks.development347 import report as previous
from docs.benchmarks.development347.report import timings, valid
from docs.benchmarks.development348.measure import (
    ARMS,
    FILES,
    HOSTS,
    ROUNDS,
    SEED,
    SIZES,
    schedule,
)

HERE = Path(__file__).resolve().parent
REVISION = "06a41f6214f255591b4ea085e6887c5f6ea9a969"
RUN = "50371186851"
ORACLE = json.loads((HERE / "oracle.json").read_bytes())
TASKS = {
    "read": "Read FITS",
    "index": "Build index",
    "selection": "Table.loc",
    "write": "Write FITS",
    "fits job": "FITS to FITS",
}


def reference(old, size):
    tier = size.removesuffix("_id")
    ref = old[tier]["rounds"][0][0]["observed"]
    oracle = ORACLE[tier]
    require(ref["positions"] == oracle["positions"], "independent position hash")
    if size == tier:
        result = dict(ref)
        result["query"] = result.pop("names")
        return result
    return dict(
        input=[ref["input"][0], ["row_id"], oracle["keys"], oracle["source"]],
        output=[ref["output"][0], ["row_id"], oracle["keys"], oracle["output"]],
        query=oracle["query"],
        positions=oracle["positions"],
        fits=ref["fits"],
    )


def validate(slot, doc, old):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "host or size")
    base = doc["tiers"]["medium"]["info"]
    for size, data in doc["tiers"].items():
        info = data["info"]
        tier = size.removesuffix("_id")
        ref = old[tier]
        by_name = tier == size
        require(info["key"] == ("name" if by_name else "row_id"), "index key")
        require(info["revision"] == REVISION and info["job"] == RUN, "measurement identity")
        require(info["sources"].keys() == set(FILES), "source set")
        require(all(map(digest, [info["native"], *info["sources"].values()])), "digest")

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
        for offset in range(1, ROUNDS + 1, 4):
            block = expected[offset : offset + 4]
            require(all(set(col) == set(ARMS) for col in zip(*block, strict=True)), "positions")
            pairs = {(a, b) for row in block for a, b in zip(row, row[1:])}
            require(len(pairs) == 12, "predecessors")
        target = reference(old, size)
        peak = 1
        for i, (order, group) in enumerate(zip(expected, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in group) == order, "order")
            for v in group:
                arm = v["arm"]
                require(v["observed"] == target, "lookup study reference")
                routes = {}
                if i == 0 and arm in ("previous", "rust"):
                    if by_name:
                        routes["table.index_lookup|rust|ascii"] = 1
                        routes["table.index_lookup.runs|rust|ascii"] = 1
                    else:
                        routes["table.index_lookup|rust|1"] = 1
                    routes["fits.table_write|rust|fixed"] = 1
                    routes["table.gather.records|rust|packed"] = 1
                    if arm == "rust":
                        routes["table.index_lookup.rows|rust|array"] = 1
                    else:
                        routes["table.gather|rust|positions"] = 1
                require(v["routes"] == routes, "traced dispatch")
                counts = {}
                if arm in ("previous", "rust"):
                    counts = dict(
                        accepted=1,
                        native_attempts=1,
                        rows=SIZES[size],
                        gather_rows=SIZES[size],
                        column_gathers=0,
                    )
                    counts["record_gathers"] = 1
                    counts["direct_gathers" if arm == "rust" else "list_gathers"] = 1
                require(v["relabel"] == counts, "slicing")
                require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "peak RSS")
                peak = v["peak_kib"]
                ns = v["ns"]
                require(
                    ns.keys() == TASKS.keys() and all(map(valid, ns.values())),
                    "clocks",
                )
                for c in (0, 1):
                    total = sum(ns[k][c] for k in ("read", "index", "selection", "write"))
                    require(total < ns["fits job"][c], "nested clocks")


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


def key(size):
    return "ID" if size.endswith("_id") else "name"


def results(jobs):
    print(f"""# Selecting SDSS photometry using Table.loc

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Four hosts](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Each size and key has 32 measured rounds. Stock and Repeat are Astropy.
List and Direct use the same Rust lookup, index updates, packed gather
and FITS writer. List creates a Python list of row numbers and converts
it back into a native vector. Direct reuses the Rust result. IDs are
source row numbers. Both queries return the same records in the same order.

Times are medians in milliseconds. Speedups are medians of paired ratios
with 95% intervals resampling whole rounds within fixed hosts. Table.loc
includes lookup and gathering. FITS to FITS adds input, index creation
and output. A repeat interval outside 0.95–1.05 withholds both speedups.
""")
    for clock, label in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {label} time

| Rows and key | Task | Stock | Repeat | List | Direct | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|""")
        gains = []
        for size, n in SIZES.items():
            for m in rows(jobs, size, clock):
                title = f"| {n:,} {key(size)} | {m['label']} |"
                ms = " | ".join(
                    "—" if m[k] is None else f"{m[k]:.3f}"
                    for k in ("stock", "repeat", "previous", "scoped")
                )
                print(title, ms, "|", interval(m["control"]), "|")
                ratios = [[m["ratio"], m["low"], m["high"]], m["additional"]]
                entries = [interval(r) if r else "—" for r in ratios]
                verdicts = [verdict(r) for r in ratios if r]
                gains.append(
                    title + " " + " | ".join(entries) + " | " + " / ".join(verdicts) + " |"
                )
        print("""
| Rows and key | Task | Astropy / Direct | List / Direct | Decisions |
|---:|---|---|---|---|""")
        print(*gains, sep="\n", end="\n\n")
    print("""## Individual hosts

Median elapsed milliseconds in the order Stock, Repeat, List and
Direct. Peak RSS in MiB includes every method
and validation in that process.

| Host | Rows and key | Table.loc | FITS to FITS | Peak MiB |
|---|---:|---|---|---:|""")
    for i, job in enumerate(jobs):
        for size, n in SIZES.items():
            entries = []
            for task in ("selection", "fits job"):
                medians = np.median(timings([job], size, task)[0], axis=0) / 1e6
                entries.append(" / ".join(f"{v:.3f}" for v in medians))
            tier = job[size]
            peak = tier["rounds"][-1][-1]["peak_kib"] / 1024
            name = job["medium"]["info"]["model"]
            print(
                f"| [{i}](host{i}.json) {name} | {n:,} {key(size)} | "
                f"{' | '.join(entries)} | {peak:.1f} |"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
