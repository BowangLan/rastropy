"""Validate all four independent jobs and resample within the same hosts."""

import argparse
import json

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development334 import confirm, report

HERE = report.HERE
REVISION = "6aba050ee99bc4d296a64eb2ab02f04254404d1e"
RUN = "50305228943"
HOSTS = range(confirm.HOSTS)
SIZES = report.SIZES


def validate(slot, doc, originals):
    require(doc["slot"] == slot and doc["tiers"].keys() == SIZES.keys(), "host or tier set")
    info = doc["tiers"]["medium"]["info"]
    files = (*report.FILES, *confirm.EXTRA)
    for size, data in doc["tiers"].items():
        report.validate(
            size, data, rev=REVISION, run=RUN, files=files, schedule=confirm.schedule(slot, size)
        )
        prev = originals[size]
        for name in ("sources", "native", "model", "platform", "cpus"):
            require(data["info"][name] == info[name], "within-host identity")
        require(data["info"]["source_fits"] == prev["info"]["source_fits"], "FITS input")
        require(
            all(info["sources"][p] == h for p, h in prev["info"]["sources"].items()), "same code"
        )
        require(data["rounds"][0][0]["observed"] == prev["rounds"][0][0]["observed"], "first study")


def load(history=False):
    originals = {size: report.read(size) for size in SIZES}
    pins = json.loads((HERE / "hosts.json").read_bytes())
    require(pins.keys() == {f"host{i}.json" for i in HOSTS}, "four hosts")
    jobs = []
    for i in HOSTS:
        path = HERE / f"host{i}.json"
        require(sha(path) == pins[path.name], "host record")
        doc = json.loads(path.read_bytes())
        validate(i, doc, originals)
        jobs.append(doc["tiers"])
    sources = jobs[0]["medium"]["info"]["sources"]
    require(all(j["medium"]["info"]["sources"] == sources for j in jobs), "source revision")
    if history:
        report.check_git(sources, REVISION)
    return jobs


def timings(jobs, size, key, clock):
    return np.array(
        [
            [
                [next(r for r in g if r["arm"] == a)["ns"][key][clock] for a in report.ARMS]
                for g in job[size]["rounds"][1:]
            ]
            for job in jobs
        ]
    )


def metrics(samples, key):
    require(samples.shape == (len(HOSTS), confirm.ROUNDS, 3), "all pairs")
    stock, repeat, rust = np.moveaxis(samples, -1, 0)
    pick = np.random.default_rng(confirm.SEED).integers(
        confirm.ROUNDS, size=(10000, len(HOSTS), confirm.ROUNDS)
    )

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
    return report.annotate(m, key, stock, repeat)


def rows(jobs, size, clock=0):
    return [metrics(timings(jobs, size, k, clock), k) for k in report.TASKS]


def results(jobs):
    print(f"""# Four-host SDSS measurements

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Protocol](CONFIRM.md) · [Original experiment](REPORT.md) · [Parity](PROOF.md)

Each arm has 48 timed visits per size. Times are medians in milliseconds.
Speedups use the ratio within each round. The 95% bootstrap intervals
hold the four hosts fixed. Noisy repeat means the stock comparison missed
the stability threshold. The FITS job includes the row constructor.
The tuple and dictionary results are separate.
""")
    for clock, heading in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {heading} time

| Rows | Input | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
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
    print("""## Hosts

Each cell gives the median elapsed milliseconds for stock, stock
repeat and Rastropy on this host. Peak RSS in MiB is the process
high-water mark for a size, including preparation and output checks.
""")
    for i, job in enumerate(jobs):
        print(f"### [Host {i}](host{i}.json) · {job['medium']['info']['model']}\n")
        print("| Rows | Astropy rows | FITS job | Tuples | Dictionaries | Peak MiB |")
        print("|---:|---|---|---|---|---:|")
        for size, n in SIZES.items():
            measurements = []
            for k in report.TASKS:
                t = np.median(timings(jobs, size, k, 0)[i], axis=0) / 1e6
                measurements.append(" / ".join(f"{v:.3f}" for v in t))
            peak = job[size]["rounds"][-1][-1]["peak_kib"]
            print(f"| {n:,} | {' | '.join(measurements)} | {peak / 1024:.1f} |")
        if i + 1 != len(HOSTS):
            print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    results(load(parser.parse_args().git))
