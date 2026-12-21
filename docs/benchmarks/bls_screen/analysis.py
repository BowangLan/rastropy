"""Measure total and typical BLS costs and replay exactly the registered CPU budgets."""

import csv
import io

import numpy as np

from docs.benchmarks.bls_screen.study import ARMS, SHARDS, TARGETS
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.keller_sample import analysis as prior
from docs.benchmarks.record_checks import qualify

CHECKS = {"stock": "control", "preview": "second", "rust": "repeat"}
BASES = ("stock", "preview")
NAMES = {"stock": "Astropy", "preview": "Earlier Rust", "rust": "Rastropy"}
MINUTES = (5, 10, 15, 20, 30, 60, 120, 240)
MINUTE_NS = 60 * 10**9


def components(clocks, pos):
    return dict(
        read=clocks["read"][pos],
        grid=sum(clocks[b]["grid"][pos] for b in ("short", "long")),
        short=clocks["short"]["search"][pos],
        long=clocks["long"]["search"][pos],
    )


def targets(docs):
    result = prior.targets(docs)
    for row, doc in zip(result, docs, strict=True):
        visits = {v["arm"]: v for v in doc["visits"]}
        require(set(visits) == set(ARMS), "missing implementation")
        stages = {}
        for pos, clock in enumerate(prior.CLOCKS):
            stages[clock] = {a: components(visits[a]["clocks"], pos) for a in ARMS}
            row[clock] = {a: prior.costs(visits[a]["clocks"], pos) for a in ARMS}
            require(
                all(sum(p.values()) == row[clock][a] for a, p in stages[clock].items()), "costs"
            )
        row["stages"] = stages
        row["shard"] = row["index"] % SHARDS
    return result


def summary(rows):
    require([r["index"] for r in rows] == list(range(len(TARGETS))), "target order")
    draws = prior.intervals()
    out = {}
    for clock in prior.CLOCKS:
        values = {a: np.array([r[clock][a] for r in rows], dtype=np.int64) for a in ARMS}
        require(all((v > 0).all() for v in values.values()), "clocks")
        result = dict(
            seconds={a: int(v.sum()) / 1e9 for a, v in values.items()},
            saved={a: int((values[a] - values["rust"]).sum()) / 1e9 for a in BASES},
            components={
                a: {
                    key: sum(r["stages"][clock][a][key] for r in rows) / 1e9
                    for key in ("read", "grid", "short", "long")
                }
                for a in ARMS
            },
        )
        for kind in ("sum", "median"):
            controls = {
                a: prior.ratios(values[a], values[b], draws, kind) for a, b in CHECKS.items()
            }
            scores = {}
            for key in BASES:
                ratio = prior.ratios(values[key], values["rust"], draws, kind)
                accepted = qualify(ratio, [controls[key], controls["rust"]])
                scores[key] = dict(ratio=ratio, decision=accepted)
            result[kind] = dict(scores=scores, controls=controls)
        out[clock] = result
    out["peak"] = {a: max(r["mib"][a] for r in rows) for a in ARMS}
    return out


def budget(rows, arm, minutes):
    """Never skip an expensive target or count a partially searched system."""
    require(len(rows) == len(prior.ORDER) and arm in ARMS and minutes >= 0, "budget")
    limit = minutes * MINUTE_NS
    chosen = []
    time = 0
    for i in prior.ORDER:
        require(rows[i]["index"] == i, "target order")
        cost = rows[i]["cpu"][arm]
        require(type(cost) is int and cost > 0, "CPU clock")
        if time + cost > limit:
            break
        time += cost
        chosen.append(rows[i])
    return dict(
        ns=time,
        indices=[r["index"] for r in chosen],
        hits=prior.count(chosen),
        printed=prior.count(chosen, "keller"),
    )


def analyze(docs):
    rows = targets(docs)
    return dict(
        systems=rows,
        costs=summary(rows),
        order=prior.ORDER,
        recovery=prior.science(rows),
        budgets={str(m): {a: budget(rows, a, m) for a in ARMS} for m in MINUTES},
    )


def table(records):
    result = io.StringIO(newline="")
    writer = csv.DictWriter(result, records[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return result.getvalue()


def visit_csv(rows):
    records = []
    for row in rows:
        for arm in ARMS:
            fields = {}
            for clock in prior.CLOCKS:
                fields[clock + "_ns"] = row[clock][arm]
                for k, v in row["stages"][clock][arm].items():
                    fields[f"{clock}_{k}_ns"] = v
            records.append(
                dict(
                    index=row["index"],
                    name=row["name"],
                    shard=row["shard"],
                    order=prior.ORDER.index(row["index"]) + 1,
                    arm=arm,
                    epochs=row["n"],
                    periods=sum(row["grids"].values()),
                    preferred=row["ref"],
                    direct=row["labels"][row["ref"]]["direct"],
                    keller=row["labels"]["keller"]["direct"],
                    winning_days=row["peak"]["days"],
                    rss_kib=int(row["mib"][arm] * 1024),
                    **fields,
                )
            )
    return table(records)


def budget_csv(budgets):
    return table(
        [
            dict(
                minutes=minutes,
                arm=arm,
                completed=r["hits"]["n"],
                used_ns=r["ns"],
                preferred=r["hits"]["direct"],
                keller=r["printed"]["direct"],
                indices=" ".join(map(str, r["indices"])),
            )
            for minutes, arms in budgets.items()
            for arm, r in arms.items()
        ]
    )
