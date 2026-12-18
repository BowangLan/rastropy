"""Verify same-query integer byte-order controls independently of the main run."""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
from astropy.table import Table

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345.report import interval
from docs.benchmarks.development348 import control, measure, report

HERE = report.HERE
RUN = "50372970328"
REVISION = "6019f858302ca9219265bd7e6877069dc6c03c25"
CASES = {
    "native": "Native · all IDs",
    "native_sample": "Native · 2,048 IDs",
    "fits_sample": "FITS · 2,048 IDs",
}


def rebuild(archive):
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        for tier in measure.TIERS:
            path = Path(tmp) / (tier + ".fits")
            _, pos = measure.prepare(archive, tier, path)
            require(measure.digest(pos) == report.ORACLE[tier]["positions"], "source order")
            t = Table.read(path)
            result[tier] = {case: control.fixture(t, pos, case)[2] for case in CASES}
    return result


def verify(slot, doc, reference, sources):
    require(doc["slot"] == slot and doc["tiers"].keys() == measure.TIERS.keys(), "cases")
    base = doc["tiers"]["medium"]["info"]
    for tier, data in doc["tiers"].items():
        info = data["info"]
        require(
            info["tier"] == tier and info["job"] == RUN and info["revision"] == REVISION, "identity"
        )
        require(
            info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "environment"
        )
        require(info["sources"].keys() == set(control.FILES), "sources")
        require(all(digest(x) for x in [info["native"], *info["sources"].values()]), "hash")
        require(
            all(info[k] == base[k] for k in ("model", "cpus", "native", "sources", "platform")),
            "host",
        )
        require(
            all(
                info[k] == sources[tier]["info"][k]
                for k in ("python", "astropy", "numpy", "source_fits", "schedule")
            ),
            "reference",
        )
        fixtures = data["fixtures"]
        require(fixtures == reference[tier] and fixtures.keys() == CASES.keys(), "fixtures")
        x, y = fixtures["native_sample"], fixtures["fits_sample"]
        require(x["endian"] == "<i8" and y["endian"] == ">i8", "byte order")
        require(
            x["columns"][1:] == y["columns"][1:] and x["columns"][0] != y["columns"][0], "fields"
        )
        require(all(x[k] == y[k] for k in ("query", "positions", "labels", "count")), "paired rows")
        require(x["count"] == control.SAMPLE * (5 if tier == "super" else 1), "sample count")
        full = fixtures["native"]
        require(full["endian"] == "<i8" and full["count"] == measure.TIERS[tier], "full")
        for a, b in (("positions", "positions"), ("query", "query"), ("labels", "output")):
            require(full[a] == report.ORACLE[tier][b], "full oracle")
        expected = control.schedule(slot, tier)
        require(len(data["rounds"]) == len(expected) == 9, "round count")
        peak = 1
        for i, (group, order) in enumerate(zip(data["rounds"], expected, strict=True)):
            require([(v["case"], v["arm"]) for v in group] == order, "visit order")
            for v in group:
                require(
                    report.valid(v["ns"]) and type(v["peak_kib"]) is int and v["peak_kib"] >= peak,
                    "timing",
                )
                peak = v["peak_kib"]
                case, arm = v["case"], v["arm"]
                n = fixtures[case]["count"]
                counters, routes = {}, {}
                if arm in ("previous", "rust"):
                    direct = arm == "rust"
                    counters["direct_gathers" if direct else "list_gathers"] = 1
                    if n >= 4096:
                        counters["record_gathers"] = 1
                    if case == "native":
                        counters.update(
                            accepted=1, native_attempts=1, rows=n, gather_rows=n, column_gathers=0
                        )
                    if not i:
                        routes["table.index_lookup|rust|1"] = 1
                        routes[
                            "table.index_lookup.rows|rust|array"
                            if direct
                            else "table.gather|rust|positions"
                        ] = 1
                        if n >= 4096:
                            routes["table.gather.records|rust|packed"] = 1
                require(v["counts"] == counters and v["routes"] == routes, "dispatch")


def load(history=False):
    pins = json.loads((HERE / "orders.json").read_bytes())
    require(pins.keys() == {f"order{i}.json" for i in range(4)}, "four order hosts")
    reference = json.loads((HERE / "order-reference.json").read_bytes())
    sources = report.previous.load(history)[0]
    jobs = []
    for i in range(4):
        p = HERE / f"order{i}.json"
        require(sha(p) == pins[p.name], "host record")
        doc = json.loads(p.read_bytes())
        verify(i, doc, reference, sources)
        jobs.append(doc["tiers"])
    versions = jobs[0]["medium"]["info"]["sources"]
    require(all(j["medium"]["info"]["sources"] == versions for j in jobs), "same sources")
    if history:
        check_git(versions, REVISION)
    return jobs


def matrix(jobs, tier, case, clock=0):
    result = []
    for job in jobs:
        rounds = []
        for visits in job[tier]["rounds"][1:]:
            t = {v["arm"]: v["ns"][clock] for v in visits if v["case"] == case}
            rounds.append([t[a] for a in measure.ARMS])
        result.append(rounds)
    return np.array(result)


def rows(jobs, tier, clock=0):
    for case, label in CASES.items():
        m = report.metrics(matrix(jobs, tier, case, clock), "selection")
        m.update(
            case=case,
            label=label,
            key="control",
            detail=f"{jobs[0][tier]['fixtures'][case]['count']:,} rows returned",
        )
        yield m


def difference(jobs, tier, clock=0):
    native = matrix(jobs, tier, "native_sample", clock)
    fits = matrix(jobs, tier, "fits_sample", clock)
    if not all(report.metrics(m, "selection")["stable"] for m in (fits, native)):
        return [[None] * 3] * 2
    random = np.random.default_rng(report.SEED).integers(8, size=(10000, 4, 8))
    result = []
    for arm in (0, 3):
        ratio = fits[:, :, arm] / native[:, :, arm]
        sample = np.take_along_axis(ratio[None, ...], random, axis=2)
        bounds = np.percentile(np.median(sample, axis=(1, 2)), [2.5, 97.5])
        result.append([float(np.median(ratio)), *bounds.tolist()])
    return result


def show(jobs):
    print(f"""# Integer byte order in a prepared SDSS index

[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Protocol](ORDER.md)

Only selection is timed. Native uses a little-endian row ID and FITS
uses a big-endian row ID. Other fields are unchanged. Times are medians
in milliseconds. Speedups are medians of 32 paired ratios with 95%
intervals across rounds within the same hosts. Each repeat control
compares two Astropy runs. A dash marks a noisy comparison.
""")
    for clock, title in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {title}

| Rows | Case | Stock | Repeat | List | Direct | Stock / Repeat | Stock / Direct | List / Direct |
|---:|---|---:|---:|---:|---:|---|---|---|""")
        for tier, n in measure.TIERS.items():
            for m in rows(jobs, tier, clock):
                ms = " | ".join(f"{m[k]:.3f}" for k in ("stock", "repeat", "previous", "scoped"))
                ratios = [m["control"], [m["ratio"], m["low"], m["high"]], m["additional"]]
                print(f"| {n:,} | {m['label']} | {ms} |", " | ".join(map(interval, ratios)), "|")
        print("""
Time with a FITS ID divided by time with a native ID for the same
2,048 targets. Ratios above one favor native byte order.

| Catalog rows | Astropy | Direct |
|---:|---|---|""")
        for tier, n in measure.TIERS.items():
            print(f"| {n:,} |", " | ".join(map(interval, difference(jobs, tier, clock))), "|")
        if clock == 0:
            print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--rebuild", type=Path)
    options = parser.parse_args()
    if options.rebuild:
        print(json.dumps(rebuild(options.rebuild), indent=2))
    else:
        show(load(options.git))
