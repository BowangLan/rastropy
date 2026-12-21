"""Compare like with like. Report the seven-versus-64 budget as a time difference."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_budget import study, verify
from docs.benchmarks.eclipse_selection import phases, signals
from docs.benchmarks.record_checks import qualify

CLOCKS = ("cpu", "wall")
STEPS = ("work", "audit", "total")
METHODS = ("stock", "rust")
STRATEGIES = ("screen", "all")
SECOND = 10**9
MINUTE = 60 * SECOND


def blocks(docs):
    groups = []
    for doc in docs:
        visits = doc["visits"]
        i = doc["batch"]
        methods = {}
        for visit in visits:
            times = {metric: {k: visit[metric][k] for k in STEPS} for metric in CLOCKS}
            methods[visit["arm"]] = dict(**times, kib=visit["kib"])
        counts = {}
        for key in STRATEGIES:
            out = doc["outcomes"][key]
            selected = [r for r in out["rows"] if r["status"] != "skipped"]
            grids = [b for pair in out["bands"].values() for b in pair.values()]
            counts[key] = dict(
                examined=len(out["rows"]),
                searched=len(selected),
                leads=sum(r["status"] == "lead" for r in selected),
                periods=sum(b["periods"] for b in grids),
                no_fit=sum(b["no_fit"] for b in grids),
                delegated=sum(b["no_fit"] > 0 for b in grids),
                delegated_periods=sum(b["periods"] for b in grids if b["no_fit"]),
            )
        groups.append(
            dict(
                index=i,
                job=verify.JOBS[i],
                indices=study.indices(i),
                order=doc["order"],
                model=doc["host"]["model"],
                cpu=doc["host"]["cpus"][0],
                methods=methods,
                counts=counts,
            )
        )
    return groups


def totals(batches):
    counts = {}
    for policy in STRATEGIES:
        rows = [b["counts"][policy] for b in batches]
        counts[policy] = {k: sum(r[k] for r in rows) for k in rows[0]}
    rss = {a: max(b["methods"][a]["kib"] for b in batches) for a in study.ARMS}
    return dict(counts=counts, rss=rss)


def times(batches, clock):
    require([b["index"] for b in batches] == list(range(study.BATCHES)), "complete batch panel")
    nums = {a: [b["methods"][a][clock] for b in batches] for a in study.ARMS}
    for rows in nums.values():
        require(
            all(0 < r["work"] == r["total"] - r["audit"] <= r["total"] for r in rows),
            "time accounting",
        )
    return nums


def interval(center, draws):
    lo, hi = np.percentile(draws, (2.5, 97.5), method="linear")
    return [float(center), float(lo), float(hi)]


def stable(bounds):
    return all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in bounds)


def budget_result(delta, repeat, controls):
    if not stable(controls):
        return "Withheld"
    center, lo, hi = delta
    if center > 0 and lo > 0 and repeat >= 0:
        return "Fits"
    if center < 0 and hi < 0 and repeat < 0:
        return "Exceeds"
    return "Inconclusive"


def statistics(batches, clock):
    vals = times(batches, clock)
    sums = {a: {k: sum(v[k] for v in visits) for k in STEPS} for a, visits in vals.items()}
    # All eight arms receive exactly the same sequence of sampled batch IDs.
    size = study.BATCHES
    idx = np.random.default_rng(study.SEED).integers(size, size=(10_000, size))
    boot = {
        a: np.array([v["work"] for v in visits], dtype=np.int64)[idx].sum(axis=1)
        for a, visits in vals.items()
    }

    def time(a):
        return sums[a]["work"]

    def ratio(a, b):
        return interval(time(a) / time(b), boot[a] / boot[b])

    def difference(a, b):
        return interval((time(a) - time(b)) / SECOND, (boot[a] - boot[b]) / SECOND)

    controls = {p: ratio(p, p + "_repeat") for p in study.POLICIES}
    comparisons = {}
    for key in STRATEGIES:
        ref, new = "stock_" + key, "rust_" + key
        result = ratio(ref, new)
        comparisons[key] = dict(
            ratio=result,
            saving=difference(ref, new),
            repeat=time(ref + "_repeat") / time(new + "_repeat"),
            decision=qualify(result, [controls[ref], controls[new]]),
        )
    same_budget = difference("stock_screen", "rust_all")
    control = (time("stock_screen_repeat") - time("rust_all_repeat")) / SECOND
    outcome = budget_result(same_budget, control, [controls["stock_screen"], controls["rust_all"]])
    return dict(
        sums=sums,
        controls=controls,
        policies=comparisons,
        budget=dict(saving=same_budget, repeat=control, decision=outcome),
    )


def rows(docs, strategy):
    all_rows = {r["Source"]: r for doc in docs for r in doc["outcomes"][strategy]["rows"]}
    require(len(all_rows) == 64, "unique source IDs")
    return [all_rows[s] for s in study.signals.sources()]


def candidates(docs):
    screen = rows(docs, "screen")
    all_stars = rows(docs, "all")
    batch = {k: d for d in docs for k in study.indices(d["batch"])}
    stars = []
    for i, (first, full) in enumerate(zip(screen, all_stars, strict=True)):
        selected = first["status"] != "skipped"
        require(not selected or first == full, "strategy changed the CSV fit")
        require(selected == full["preselected"], "screen")
        name = full["Source"]
        doc = batch[i]
        measured = doc["outcomes"]["all"]["bands"][name]
        stars.append(
            dict(
                index=i,
                source=name,
                batch=doc["batch"],
                selected=selected,
                **{
                    k: v
                    for k, v in full.items()
                    if k not in ("Source", "preselected", "exposure_ids")
                },
                grid={
                    k: dict(periods=b["periods"], no_fit=b["no_fit"]) for k, b in measured.items()
                },
            )
        )
    return stars


def follow_up(stars):
    """Replay the original fixed-phase diagnostic only for candidates, outside all clocks."""
    path = signals.HERE / "later.csv.xz"
    require(
        sha(path) == "643e5b5d59d9e9d41663934d5442abf029efe1e79d4d1b0b7897879f3230ac8a",
        "later photometry",
    )
    initial, later = signals.load(), signals.load(path)
    result = {}
    for star in stars:
        if star["status"] != "lead":
            continue
        i, key = star["index"], star["source"]
        signal = signals.assign(i, initial[key])
        require(star["origin_hjd"] == signal.origin, "discovery time origin")
        s = signals.prepare(later[key], i, "observed", signal, later=True)
        require(s.info["eligible"], "held-out coverage")
        result[key] = phases.prediction(
            s.time,
            -s.flux,
            dict(days=star["days"], center=star["center_days"], duration=star["duration_days"]),
        )
    return result


def compare(docs):
    verify.coverage(docs)
    grouped = blocks(docs)
    stars = candidates(docs)
    return dict(
        batches=grouped,
        stars=stars,
        follow_up=follow_up(stars),
        **totals(grouped),
        **{clock: statistics(grouped, clock) for clock in CLOCKS},
    )


def clocks_csv(result):
    records = []
    for block in result["batches"]:
        for pos, arm in enumerate(block["order"]):
            impl, policy, *repeat = arm.split("_")
            v = block["methods"][arm]
            records.append(
                dict(
                    batch=block["index"],
                    job=block["job"],
                    model=block["model"],
                    logical_cpu=block["cpu"],
                    order=pos,
                    implementation=impl,
                    strategy=policy,
                    repeat=bool(repeat),
                    rss_kib=v["kib"],
                    **block["counts"][policy],
                    **{f"{clock}_{k}_ns": v[clock][k] for clock in CLOCKS for k in STEPS},
                )
            )
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return text.getvalue()
