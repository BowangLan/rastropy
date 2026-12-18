"""Validate and report the single-interpreter experiment without pooling designs."""

import argparse
import subprocess
from copy import deepcopy

from analysis import LABEL, WEB, fmt, read, summary, times
from run import ARMS, HERE, ROOT, SIZES, require, s, sha
from schedule import ENV
from shared import EXTRA, TASKS
from verify import VERSIONS, digest, valid, visits

SOLAR = tuple(k for k in SIZES if k != "guide")
REV = "359352548d007ea7c2c3d9d5e92e084cf229673c"
RUN = 50223311605


def check(tier, d, first):
    host = d["host"]
    require(d["complete"] is True and d["tier"] == tier and d["atlas"] == s.ATLAS, "input")
    require(
        d["source"] == first["source"] and d["extra"] == {p: sha(ROOT / p) for p in EXTRA},
        "sources",
    )
    require(
        d["versions"] == VERSIONS
        and host["revision"] == REV
        and host["python"] == "3.12.16"
        and host["environment"] == ENV
        and len(host["cpus"]) == 1
        and host["schedule"] == first["host"]["schedule"],
        "runtime",
    )
    require(
        type(d["pid"]) is int and d["pid"] > 0 and valid(d["binary"]) and valid(d["wheel"]),
        "worker",
    )
    require(
        all(d["inputs"][k] == first["processes"]["stock"]["inputs"][k] for k in ("x", "y")), "data"
    )
    visits(tier, d, d["inputs"], 5)
    peaks = [
        row["samples"][arm][key]["peak"]
        for row in d["rounds"]
        for arm in row["order"]
        for key in TASKS
    ]
    require(peaks == sorted(peaks), "cumulative process memory")


def verify(git):
    pins = read("shared/pins")
    require(
        set(pins) == set(SOLAR)
        and all(sha(HERE / "shared" / (k + ".json")) == v for k, v in pins.items()),
        "archive",
    )
    if git:
        d = read("shared/large")
        for path, h in (d["source"] | d["extra"]).items():
            blob = subprocess.check_output(["git", "show", f"{REV}:{path}"], cwd=ROOT)
            require(digest(blob) == h, path)
    for tier in SOLAR:
        d = read("shared/" + tier)
        first = read(tier)
        check(tier, d, first)
        for path, value in [
            (("host", "cpus"), [1, 2]),
            (("atlas",), ""),
            (("extra",), {}),
            (("binary",), None),
            (("inputs", "x"), []),
            (("rounds", 4, "samples", "previous", "fit", "n"), 0),
            (("rounds", 2, "samples", "stock", "basis", "peak"), 1),
            (("rounds", 0, "samples", "current", "values", "calls"), {}),
            (("rounds", 6, "samples", "control", "fit", "digest"), "0" * 64),
            (("reference", "values", "warnings"), ["unexpected"]),
        ]:
            changed = deepcopy(d)
            obj = changed
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            try:
                check(tier, changed, first)
            except ValueError:
                continue
            raise AssertionError(path)
    print("Verified 756 batches including warmups and rejected 30 altered records")


def results():
    for tier in SOLAR:
        data = read("shared/" + tier)
        for key in ("fit", "values", "basis"):
            yield tier, key, summary(data, key, solar_rounds=20)


def report():
    rows = list(results())
    print(f"""# Solar fits with shared inputs

[Design](../SHARED.md) · [Code]({WEB}/tree/{REV}) ·
[Hosted jobs]({WEB}/actions/runs/{RUN}) · [Original results](../REPORT.md)

Each job runs stock, a second stock visit, the Jacobian scope and the
extended scope in one Python process. The two stock modes use the
original Astropy methods with Rastropy imported. The three jobs use
different hosts. Compare modes within a row.

## Elapsed milliseconds per invocation

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, key, m in rows:
        print(f"| [{tier}]({tier}.json) | {LABEL[key]} | {times(m['ms'])} |")
    print("""
## Paired ratios and 95% bootstrap intervals

These ratios use 20 measured rounds after warmup. A ratio above one
favors the extended scope. An unstable stock repeat rules out a decision.

| Size | Task | Stock / current | Previous / current | Stock / repeat | vs stock | vs previous |
|---|---|---|---|---|---|---|""")
    for tier, key, m in rows:
        a, b, c = (fmt(m[k]) for k in ("stock", "previous", "control"))
        print(f"| {tier} | {LABEL[key]} | {a} | {b} | {c} | {m['decision']} | {m['incremental']} |")
    print("""
## CPU milliseconds per invocation

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, key, m in rows:
        print(f"| {tier} | {LABEL[key]} | {times(m['cpu'])} |")
    print("""
## Peak process RSS across all modes

| Size | Processor | Peak MiB |
|---|---|---:|""")
    for tier in SOLAR:
        doc = read("shared/" + tier)
        peak = max(
            v["peak"] for r in doc["rounds"] for arm in ARMS for v in r["samples"][arm].values()
        )
        print(f"| {tier} | {doc['host']['model']} | {peak / 1024:.1f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        report()
    else:
        verify(args.git)
