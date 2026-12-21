"""Cross-check all local timing records from a release matrix, including withheld ratios."""

import argparse
import csv
import io
import json
from collections import Counter
from copy import deepcopy
from statistics import median

import numpy as np

from docs.benchmarks import record_checks
from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.release_replay import rounding
from rastropy import _demo as demo
from rastropy import _demo_report as render

SEED = 3821026
ARMS = ("astropy", "stock_repeat", "rastropy", "rust_repeat")
REASONS = dict(blocks="measures", eclipse="fast likelihood grid")
CLOCKS = ("cpu", "wall")
EXAMPLE = "v7-x86312"


def answers():
    """Recompute stock answers locally and predict the fused platform rounding."""
    block = demo.Case("blocks").step(False, timed=False)[0]
    case = demo.Case("eclipse")
    values = case.fit(False)
    case.unchanged()
    x86 = dict(blocks=block, eclipse=case.result(values))
    p, d, t = values.period, values.duration, values.transit_time
    require(len(p) == 8193 and len(block["edges"]) == 33, "focused search")
    u, alternate = rounding.rebuild(p, d, t, min(case.durations) / 10, 10)
    unequal = np.flatnonzero(t != u)
    diff = rounding.membership_differences(case.t, p, d, t, u, unequal)
    require(alternate == 0 and u[x86["eclipse"]["winner"]] == x86["eclipse"]["center"], "peak")
    arm = deepcopy(x86)
    arm["eclipse"]["hashes"]["transit_time"] = digest(u)
    return {"x86": x86, "arm": arm, "apple": arm}, dict(
        changed=len(unequal), largest=float(np.max(abs(t - u))), **diff
    )


def statistics(values, clock, method, groups):
    """Replicate the demo bootstrap with the common published decision function."""
    draws = np.random.default_rng(SEED).integers(8, size=(10000, 8))
    matrix = np.array([[row[a][clock] for a in ARMS] for row in values], dtype=np.float64)
    require(matrix.shape == (8, 4) and np.all(matrix > 0), "paired matrix")
    a, ac, b, bc = matrix.T
    controls = [record_checks.estimate(x, draws) for x in [a / ac, b / bc]]
    ratio = record_checks.estimate(a / b, draws)
    d = record_checks.qualify(ratio, controls)
    n = groups * (2 if method == "blocks" else 1)
    return dict(
        ms={k: float(np.median(matrix[:, i])) / n / 1e6 for i, k in enumerate(ARMS)},
        controls=controls,
        ratio=None if d == "Withheld" else ratio,
        status="noisy" if d == "Withheld" else d.lower(),
    )


def check_report(data, version, ref):
    require(set(data) == {"machine", "data", "durations", "format", "methods"}, "schema")
    require(
        type(data["format"]) is int
        and data["format"] == version
        and (data["data"], data["durations"]) == (demo.DATA, demo.WIDTHS),
        "demo input",
    )
    require(set(data["methods"]) == set(REASONS), "both calls")
    for method, item in data["methods"].items():
        require(set(item) == {"answer", "route", "summary", "visits"}, "case")
        require(item["route"] == dict(backend="rust", reason=REASONS[method]), "Rust route")
        require(canonical(item["answer"]) == canonical(ref[method]), "reference fit")
        rows = item["visits"]
        groups = 4 if version == 2 and method == "blocks" else 1
        require(len(rows) == 32 * groups, "complete timing")
        schedule = demo.schedule() if version == 1 else demo.schedule(method)
        expected = [(i, arm) for i, row in enumerate(schedule, 1) for arm in row]
        require([(r["round"], r["arm"]) for r in rows] == expected, "visit order")
        matrix = [{arm: Counter() for arm in ARMS} for _ in range(8)]
        for v in rows:
            require(
                set(v) == {"round", "arm", *CLOCKS} and type(v["round"]) is int, "record fields"
            )
            for clock in CLOCKS:
                require(type(v[clock]) is int and 0 < v[clock] < 2**63, "positive times")
                matrix[v["round"] - 1][v["arm"]][clock] += v[clock]
        reproduced = {clock: statistics(matrix, clock, method, groups) for clock in CLOCKS}
        require(canonical(reproduced) == canonical(item["summary"]), "paired statistics")


def prior(visits, version, clock):
    """Describe the preceding arm. Never count the v1 untimed call in this diagnostic."""
    first = ARMS[:2]
    pairs = []
    for i, row in enumerate(visits):
        if row["arm"] in first:
            continue
        if version == 2 and i % 16 == 0:
            before = visits[i + 15]["arm"]
        elif i == 0:
            continue
        else:
            before = visits[i - 1]["arm"]
        pairs.append((before in first, row[clock]))
    out = {}
    for stock, tag in [(True, "after_astropy"), (False, "after_rust")]:
        times = [t for p, t in pairs if p == stock]
        out[tag + "_groups"] = len(times)
        out[tag + "_us"] = median(times) / 2000
    return out


def analyze(run):
    docs = c.read(run)
    refs, diagnostic = answers()
    rows = []
    for key, (entry, data) in docs.items():
        tag, system, arch, *_ = c.base.HOSTS[entry["host"]]
        check_report(data, run.version, refs[tag])
        for method, item in data["methods"].items():
            for clock in CLOCKS:
                summary = item["summary"][clock]
                ratio = summary["ratio"] or ("", "", "")
                rows.append(
                    dict(
                        install=key,
                        job=entry["id"],
                        system=system,
                        arch=arch,
                        python=entry["python"],
                        astropy=data["machine"]["astropy"],
                        method=method,
                        clock=clock,
                        visits=len(item["visits"]),
                        **{k + "_ms": summary["ms"][k] for k in ARMS},
                        **{
                            key + "_" + field: bound
                            for key, checks in zip(
                                ("stock", "rust"), summary["controls"], strict=True
                            )
                            for field, bound in zip(("repeat", "low", "high"), checks, strict=True)
                        },
                        speedup=ratio[0],
                        low=ratio[1],
                        high=ratio[2],
                        status=summary["status"],
                        **(prior(item["visits"], run.version, clock) if method == "blocks" else {}),
                    )
                )
    return rows, diagnostic, docs[EXAMPLE][1]


def timeline(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def artifacts(run):
    rows, diagnostic, demo_example = analyze(run)
    name = "compare.html" if run.version == 1 else f"v{run.version}/compare.html"
    return {
        name: render.page(demo_example),
        f"v{run.version}/results.csv": timeline(rows),
        f"v{run.version}/rounding.json": (
            json.dumps(diagnostic, indent=2, sort_keys=True) + "\n"
        ).encode(),
    }


def publish(run, *, check=False):
    for name, raw in artifacts(run).items():
        p = c.HERE / name
        if check:
            require(p.read_bytes() == raw, "reproduce " + name)
        else:
            c.write(p, raw)
        print(name, len(raw), digest(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    publish(c.ORIGINAL, check=args.check)
    publish(c.BALANCED, check=args.check)
