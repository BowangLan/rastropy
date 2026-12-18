"""Verify four SDSS name-lookup jobs, then resample complete rounds within jobs."""

import argparse
import json
from pathlib import Path

import numpy as np

from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development335.measure import ARMS, FILES, HOSTS, ROUNDS, SEED, SIZES, schedule

HERE = Path(__file__).resolve().parent
REVISION = "bd7614fbe2a9abee424a482dd67bf04e6d700c9a"
RUN = "50308646060"
TASKS = {
    "positions": ("Find positions", "table.loc_indices[names]", "Look up every name in the index."),
    "selection": ("Select rows", None, "Look up names and gather all matching rows."),
    "fits job": ("FITS to FITS", None, "Read FITS, index names, select rows and write FITS."),
}


def validate(slot, doc):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "slot or tiers")
    base = doc["tiers"]["medium"]["info"]
    for size, data in doc["tiers"].items():
        info = data["info"]
        require(info["revision"] == REVISION and info["job"] == RUN, "revision or job")
        require(
            info["size"] == size
            and info["rows"] == SIZES[size]
            and info["requests"] == min(SDSS_ROWS, SIZES[size])
            and info["inputs"] == SDSS_SHA,
            "catalog",
        )
        require(
            info["python"] == "3.12.16" and info["astropy"] == "7.2.4" and info["numpy"] == "2.5.5",
            "versions",
        )
        require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "host")
        require(
            all(info[k] == base[k] for k in ("cpus", "model", "platform", "native", "sources")),
            "host identity",
        )
        require(
            info["sources"].keys() == set(FILES)
            and info["schedule"] == info["sources"]["docs/benchmarks/development275/schedule.py"],
            "files",
        )
        require(
            all(map(digest, [info["native"], info["source_fits"], *info["sources"].values()])),
            "digest",
        )
        expected = schedule(slot, size)
        require(len(data["rounds"]) == len(expected) == 1 + ROUNDS, "rounds")
        ref = data["rounds"][0][0]["observed"]
        require(
            ref.keys() == {"input", "output", "positions", "names", "fits"}
            and all(digest(ref[k]) for k in ("positions", "names", "fits")),
            "selection",
        )
        for table in ("input", "output"):
            columns, primary, keys, labels = ref[table]
            require(primary == ["name"] and all(map(digest, (columns, keys, labels))), "index")
        require(ref["input"][2] == ref["output"][2], "same sorted name keys")
        peak = 1
        for i, (order, group) in enumerate(zip(expected, data["rounds"], strict=True)):
            require(tuple(v["arm"] for v in group) == order, "order")
            for v in group:
                wanted = (
                    {"table.index_lookup|rust|ascii": 1} if i == 0 and v["arm"] == "rust" else {}
                )
                require(v["routes"] == wanted and v["observed"] == ref, "dispatch or output")
                require(type(v["peak_kib"]) is int and v["peak_kib"] >= peak, "peak RSS")
                peak = v["peak_kib"]
                ns = v["ns"]
                require(
                    ns.keys() == TASKS.keys()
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
                    "nesting",
                )


def load(history=False):
    pins = json.loads((HERE / "hosts.json").read_bytes())
    require(pins.keys() == {f"host{i}.json" for i in range(HOSTS)}, "four hosts")
    jobs = []
    for i in range(HOSTS):
        path = HERE / f"host{i}.json"
        require(sha(path) == pins[path.name], "host record")
        doc = json.loads(path.read_bytes())
        validate(i, doc)
        jobs.append(doc["tiers"])
    for size, first in jobs[0].items():
        for job in jobs[1:]:
            require(
                all(job[size]["info"][k] == first["info"][k] for k in ("sources", "source_fits")),
                "same code and input",
            )
            require(
                job[size]["rounds"][0][0]["observed"] == first["rounds"][0][0]["observed"],
                "same output",
            )
    if history:
        check_git(jobs[0]["medium"]["info"]["sources"], REVISION)
    return jobs


def timings(jobs, size, key, clock):
    return np.array(
        [
            [
                [next(r for r in g if r["arm"] == a)["ns"][key][clock] for a in ARMS]
                for g in job[size]["rounds"][1:]
            ]
            for job in jobs
        ]
    )


def metrics(samples, key):
    require(samples.shape == (HOSTS, ROUNDS, 3), "all pairs")
    stock, repeat, rust = np.moveaxis(samples, -1, 0)
    pick = np.random.default_rng(SEED).integers(ROUNDS, size=(10000, HOSTS, ROUNDS))

    def limits(ratios):
        resampled = np.take_along_axis(ratios[None, ...], pick, axis=2)
        return np.percentile(np.median(resampled, axis=(1, 2)), [2.5, 97.5]).tolist()

    left, right = limits(stock / repeat)
    low, high = limits(stock / rust)
    m = dict(
        stock=float(np.median(stock) / 1e6),
        scoped=float(np.median(rust) / 1e6),
        ratio=float(np.median(stock / rust)),
        low=low,
        high=high,
        stable=0.95 <= left <= right <= 1.05,
        repeat_interval=[left, right],
    )
    return annotate(m, key, stock, repeat)


def annotate(m, key, stock, repeat):
    name, call, note = TASKS[key]
    if not m["stable"]:
        verdict = "Unstable"
        m["ratio"] = None
    elif m["ratio"] > 1.05 and m["low"] > 1:
        verdict = "Faster"
    elif m["ratio"] < 0.95 and m["high"] < 1:
        verdict = "Slower"
    else:
        verdict = "Inconclusive"
    m.update(
        repeat=float(np.median(repeat) / 1e6),
        control=float(np.median(stock / repeat)),
        note={
            "Faster": "",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
            "Inconclusive": "No clear gain",
        }[verdict],
        verdict=verdict,
        operation=key,
        label=name,
        call=call,
        work=note,
        scope="accelerate_index_lookup",
    )
    return m


def rows(jobs, size, clock=0):
    return [metrics(timings(jobs, size, k, clock), k) for k in TASKS]


def results(jobs):
    print(f"""# SDSS DR7 target lookup by name

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Protocol](METHOD.md) · [Parity](PROOF.md)

Each arm has 48 timed visits per size. Times are medians in milliseconds.
Speedups use the ratio within each round. The 95% bootstrap intervals
hold the four hosts fixed. Noisy repeat means the stock comparison missed
the stability threshold. The three clocks are nested. Selection includes
lookup. The FITS job also includes both file operations and indexing.
The last two sizes request the same 105,783 names. Each returns one or
five measurements per name.
""")
    for clock, heading in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {heading} time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|""")
        for size, n in SIZES.items():
            for m in rows(jobs, size, clock):
                left, right = m["repeat_interval"]
                gain = (
                    "—"
                    if m["ratio"] is None
                    else f"{m['ratio']:.3f}× [{m['low']:.3f}, {m['high']:.3f}]"
                )
                print(
                    f"| {n:,} | {m['label']} | {m['stock']:.3f} | {m['repeat']:.3f} | "
                    f"{m['scoped']:.3f} | {gain} | {m['control']:.3f}× "
                    f"[{left:.3f}, {right:.3f}] | {m['verdict']} |"
                )
        print()
    print("""## Where the file job spends its time

For each visit subtract the two adjacent elapsed clocks before taking
medians. The last column gives the median share of that visit's time
spent gathering rows. These descriptive component medians need not add
to the median job time.

| Rows | Arm | Name lookup (ms) | Gather rows (ms) | Files and index (ms) | Gather share |
|---:|---|---:|---:|---:|---:|""")
    for size, n in SIZES.items():
        find, selection, total = [timings(jobs, size, key, 0) for key in TASKS]
        gather = selection - find
        for arm, label in enumerate(("Astropy", "Repeat", "Rastropy")):
            parts = [np.median(t[:, :, arm]) / 1e6 for t in (find, gather, total - selection)]
            share = np.median(gather[:, :, arm] / total[:, :, arm])
            print(
                f"| {n:,} | {label} | "
                + " | ".join(f"{m:.3f}" for m in parts)
                + f" | {share:.1%} |"
            )
    print()
    print("""## Hosts

Each cell gives the median elapsed milliseconds for stock, stock
repeat and Rastropy on this host. Peak RSS in MiB is the process
high-water mark for a size, including preparation and output checks.
""")
    for i, job in enumerate(jobs):
        print(f"### [Host {i}](host{i}.json) · {job['medium']['info']['model']}\n")
        print("| Rows | Find positions | Select rows | FITS job | Peak MiB |")
        print("|---:|---|---|---|---:|")
        for size, n in SIZES.items():
            measurements = []
            for k in TASKS:
                t = np.median(timings(jobs, size, k, 0)[i], axis=0) / 1e6
                measurements.append(" / ".join(f"{v:.3f}" for v in t))
            peak = job[size]["rounds"][-1][-1]["peak_kib"]
            print(f"| {n:,} | {' | '.join(measurements)} | {peak / 1024:.1f} |")
        if i + 1 != HOSTS:
            print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
