"""Reconstruct the SDSS write and end-to-end comparisons from raw clocks."""

import argparse
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345 import report as previous
from docs.benchmarks.development346.measure import (
    ARMS,
    FILES,
    HOSTS,
    ROUNDS,
    SEED,
    SIZES,
    STRESS,
    schedule,
    stress_orders,
)

HERE = Path(__file__).resolve().parent
REVISION = "6240b1a9caae18451578aa95e2e6ccba8d4ca2fe"
RUN = "50364500261"
ORACLE = json.loads((HERE / "oracle.json").read_bytes())
TASKS = {
    "read": "Read FITS",
    "index": "Build index",
    "positions": "Look up names",
    "gather": "Gather rows",
    "selection": "Select by name",
    "write": "Write FITS",
    "fits job": "FITS to FITS",
}


def valid(ns):
    return len(ns) == 2 and all(type(t) is int and t > 0 for t in ns)


def check_stress(stress, slot, peak):
    ref = ORACLE["stress"]
    require(stress["rows"] == STRESS and stress["columns"] == ref["columns"], "stress contents")
    rounds = stress["rounds"]
    require(len(rounds) == 7, "stress rounds")
    for i, (order, group) in enumerate(zip(stress_orders(slot), rounds, strict=True)):
        require(tuple(v["arm"] for v in group) == order, "stress order")
        for v in group:
            require(v["fits"] == ref["fits"] and v["length"] == ref["length"], "stress file")
            routes = {"fits.table_write|rust|fixed": 1} if i == 0 and v["arm"] == "rust" else {}
            require(v["routes"] == routes and valid(v["ns"]), "stress audit or clock")
            require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "stress RSS")
            peak = v["peak_kib"]


def validate(slot, doc, old):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "host or size")
    base = doc["tiers"]["medium"]["info"]
    for size, data in doc["tiers"].items():
        info = data["info"]
        ref = old[size]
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
        reference = ref["rounds"][0][0]["observed"]
        require(reference["fits"] == ORACLE[size], "independent FITS bytes")
        peak = 1
        for i, (order, group) in enumerate(zip(expected, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in group) == order, "order")
            for v in group:
                arm = v["arm"]
                require(v["observed"] == reference, "lookup study reference")
                routes = {}
                if i == 0 and arm in ("previous", "rust"):
                    routes["table.index_lookup|rust|ascii"] = 1
                    routes["table.gather|rust|positions"] = 1
                    routes["table.index_lookup.runs|rust|ascii"] = 1
                    if arm == "rust":
                        routes["fits.table_write|rust|fixed"] = 1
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
                    counts["list_gathers"] = 1
                require(v["relabel"] == counts, "slicing")
                require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "peak RSS")
                peak = v["peak_kib"]
                ns = v["ns"]
                require(
                    ns.keys() == TASKS.keys() - {"gather"} and all(map(valid, ns.values())),
                    "clocks",
                )
                for c in (0, 1):
                    total = sum(ns[k][c] for k in ("read", "index", "selection", "write"))
                    require(
                        ns["positions"][c] < ns["selection"][c] and total < ns["fits job"][c],
                        "nested clocks",
                    )
        require(("stress" in data) == (size == "super"), "stress location")
        if size == "super":
            check_stress(data["stress"], slot, peak)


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


def timings(jobs, size, task, clock=0):
    stress = size == "stress"
    arms = ("stock", "repeat", "rust") if stress else ARMS

    def extract(row):
        ns = row["ns"]
        if stress:
            return ns[clock]
        if task == "gather":
            return ns["selection"][clock] - ns["positions"][clock]
        return ns[task][clock]

    result = []
    for job in jobs:
        data = job["super"]["stress"] if stress else job[size]
        rounds = []
        for group in data["rounds"][1:]:
            lookup = {r["arm"]: extract(r) for r in group}
            rounds.append([lookup[a] for a in arms])
        result.append(rounds)
    return np.asarray(result)


def metrics(times, task):
    hosts, count, arms = times.shape
    require(hosts == HOSTS and (count, arms) in ((ROUNDS, 4), (6, 3)), "all rounds")
    draws = np.random.default_rng(SEED).integers(count, size=(10000, hosts, count))

    def interval(values):
        selected = np.take_along_axis(values[None, ...], draws, axis=2)
        ci = np.percentile(np.median(selected, axis=(1, 2)), [2.5, 97.5])
        return [float(np.median(values)), *ci.tolist()]

    stock, repeat, *prior, rust = np.moveaxis(times, -1, 0)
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
        additional=gain(prior[0]) if prior else None,
        stock=float(np.median(stock) / 1e6),
        repeat=float(np.median(repeat) / 1e6),
        previous=float(np.median(prior[0]) / 1e6) if prior else None,
        scoped=float(np.median(rust) / 1e6),
    )


def rows(jobs, size, clock=0, tasks=None):
    if tasks is None:
        tasks = ("write",) if size == "stress" else TASKS
    return [metrics(timings(jobs, size, task, clock), task) for task in tasks]


def results(jobs):
    print(f"""# Writing FITS tables and selecting SDSS photometry

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Four hosts](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Each catalog case has 32 rounds. The 4,231,320-row stress case repeats
five-band measurements eight times. It only measures output, with 24
rounds. Stock and Repeat are Astropy. Previous uses Rust for lookup and
gathering. Rastropy adds Rust output packing. Both use the same binary.
The write-only stress test omits Previous because the search is absent.

Times are medians in milliseconds. Speedups are medians of paired
ratios. The intervals resample whole rounds within fixed hosts. Selection
contains lookup and gathering. The full FITS time includes reading, indexing,
selection and output. The controls compare two Astropy visits. A control
interval outside 0.95–1.05 withholds both speedups for that row.
""")
    for clock, label in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {label} time

| Rows | Task | Stock | Repeat | Previous | Rastropy | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|""")
        gains = []
        for size, n in {**SIZES, "stress": STRESS}.items():
            for m in rows(jobs, size, clock):
                title = f"| {n:,} | {m['label']} |"
                ms = " | ".join(
                    "—" if m[k] is None else f"{m[k]:.3f}"
                    for k in ("stock", "repeat", "previous", "scoped")
                )
                print(title, ms, "|", previous.interval(m["control"]), "|")
                ratios = [[m["ratio"], m["low"], m["high"]], m["additional"]]
                entries = [previous.interval(r) if r else "—" for r in ratios]
                verdicts = [previous.verdict(r) for r in ratios if r]
                gains.append(
                    title + " " + " | ".join(entries) + " | " + " / ".join(verdicts) + " |"
                )
        print("""
| Rows | Task | Astropy / Rastropy | Previous / Rastropy | Decisions |
|---:|---|---|---|---|""")
        print(*gains, sep="\n", end="\n\n")
    print("""## Individual hosts

Median elapsed milliseconds in the order Stock, Repeat, Previous
(when applicable), Rastropy. Peak RSS in MiB includes every method
and validation in that process. Stress follows the five-band job.

| Host | Rows | Write FITS | FITS to FITS | Peak MiB |
|---|---:|---|---|---:|""")
    for i, job in enumerate(jobs):
        for size, n in {**SIZES, "stress": STRESS}.items():
            entries = []
            for key in ("write", "fits job"):
                if size == "stress" and key != "write":
                    entries.append("—")
                    continue
                medians = np.median(timings([job], size, key)[0], axis=0) / 1e6
                entries.append(" / ".join(f"{v:.3f}" for v in medians))
            tier = job["super"]["stress"] if size == "stress" else job[size]
            peak = tier["rounds"][-1][-1]["peak_kib"] / 1024
            name = job["medium"]["info"]["model"]
            print(f"| [{i}](host{i}.json) {name} | {n:,} | {' | '.join(entries)} | {peak:.1f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
