"""The two timing estimands, fixed budget replay and predeclared period checks."""

import csv
import json
from collections import Counter
from fractions import Fraction

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import ARMS
from docs.benchmarks.keller_sample.archive import HERE, catalog
from docs.benchmarks.keller_sample.scoring import HARMONICS
from docs.benchmarks.keller_sample.study import SHARDS, TARGETS
from docs.benchmarks.record_checks import qualify
from examples.keller_population import BANDS

CLOCKS = ("wall", "cpu")
SEED = 3832026
HOURS = (1, 2, 4)
ORDER = np.random.default_rng(SEED).permutation(len(TARGETS)).tolist()
GROUPS = (
    ("1", "keller"),
    ("A3", "keller"),
    ("A4", "burdge"),
    ("A4", "keller"),
    ("A3", "burdge"),
)
NS_PER_HOUR = 3600 * 10**9


def intervals():
    """Stratify by runner. Return the same target draws for every arm and clock."""
    rng = np.random.default_rng(SEED)
    ids = np.arange(len(TARGETS))
    columns = [ids[i::SHARDS] for i in range(SHARDS)]
    return np.concatenate([rng.choice(x, (10000, len(x))) for x in columns], axis=1)


def ratios(a, b, indices, kind):
    if kind == "sum":
        center = a.sum() / b.sum()
        series = a[indices].sum(axis=1) / b[indices].sum(axis=1)
    elif kind == "median":
        center = np.median(a / b)
        series = np.median((a / b)[indices], axis=1)
    else:
        raise ValueError("estimand")
    bounds = np.percentile(series, [2.5, 97.5], method="linear")
    return [float(center), *map(float, bounds)]


def aggregate(rows):
    draws = intervals()
    require([d["index"] for d in rows] == list(range(len(TARGETS))), "target order")
    result = {}
    for clock in CLOCKS:
        samples = {a: np.asarray([d[clock][a] for d in rows], dtype=np.int64) for a in ARMS}
        require(all((x > 0).all() for x in samples.values()), "positive clocks")
        output = dict(
            seconds={a: int(x.sum()) / 1e9 for a, x in samples.items()},
            saved=int((samples["stock"] - samples["rust"]).sum()) / 1e9,
        )
        for kind in ("sum", "median"):
            ratio = ratios(samples["stock"], samples["rust"], draws, kind)
            checks = {
                a: ratios(samples[a], samples[b], draws, kind)
                for a, b in (("stock", "control"), ("rust", "repeat"))
            }
            output[kind] = dict(
                ratio=ratio, checks=checks, decision=qualify(ratio, checks.values())
            )
        result[clock] = output
    result["peak"] = {a: max(r["mib"][a] for r in rows) for a in ARMS}
    return result


def costs(clocks, pos):
    return clocks["read"][pos] + sum(
        clocks[b][stage][pos] for b in ("short", "long") for stage in ("grid", "search")
    )


def residuals(period, step, duration, baseline, printed, scale=1):
    """Exploratory phase drift and finite printing precision. Never rescore a target."""
    label = Fraction(printed) / scale
    half = Fraction(1, 2 * scale * 10 ** len(printed.partition(".")[2]))
    require(label > half and step > 0, "period interval")
    f = Fraction(1) / Fraction(period)
    out = []
    for k in HARMONICS:
        lo = k / (label + half)
        hi = k / (label - half)
        minimum = max(lo - f, f - hi, 0) / Fraction(step)
        cycles = float(abs(f - k / label)) * baseline
        out.append(
            dict(
                k=k,
                minimum=float(minimum),
                within_rounding=minimum <= 1,
                drift=cycles,
                widths=cycles * period / duration,
            )
        )
    return out


def cut_reasons(r, c):
    before = [
        text
        for flag, text in (
            (r["epochs"] < 100, "fewer than 100 epochs"),
            (r["variance_ratio"] < 1.5, "low variance"),
            (r["skew"] <= 0, "nonpositive skew"),
            (r["faint"] < 5, "fewer than five faint points"),
        )
        if flag
    ]
    after = [
        text
        for flag, text in (
            (c["duration"] > 0.5 * c["days"], "duration exceeds half the period"),
            (min(abs(c["days"] - p) for p in (0.02, 0.1)) <= 0.0005, "excluded period"),
            (c["in_transit"] < 5, "fewer than five points in eclipse"),
        )
        if flag
    ]
    require((not before) == r["accepted"] and (not after) == c["accepted"], "cut logic")
    return dict(pre=before, post=after)


def record(index, doc, table, archive):
    require(doc["index"] == index and table["name"] == TARGETS[index], "target")
    block = doc["science"]
    preferred = "burdge" if table["table"] == "A4" else "keller"
    clocks = {v["arm"]: v["clocks"] for v in doc["visits"]}
    selected = block["decision"]["selected"]
    bands = block["bands"]
    best = bands[selected]
    candidate = best["candidate"]
    initial = block["initial"]
    with (HERE / "burdge.csv").open() as source:
        independent = {r["name"]: r["period_seconds"] for r in csv.DictReader(source)}
    labels = {}
    for key, values in block["decision"]["labels"].items():
        if key == "keller":
            printed, scale = table["period_days"], 1
        else:
            require(key == "burdge", "label")
            printed, scale = independent[table["name"]], 86400
        require(float(printed) / scale == values["period"], "published period")
        extra = residuals(
            candidate["days"],
            best["df"],
            candidate["duration"],
            best["baseline_days"],
            printed,
            scale,
        )
        labels[key] = dict(**values, printed=printed, diagnostics=extra)
    if preferred == "burdge":
        require("burdge" in labels, "precise A4 label")
    return dict(
        index=index,
        name=table["name"],
        table=table["table"],
        ref=preferred,
        n=initial["epochs"],
        clear=archive["clear"],
        pre=initial["accepted"],
        cuts=initial,
        post=candidate["accepted"],
        reasons=cut_reasons(initial, candidate),
        selected=selected,
        peak=candidate,
        labels=labels,
        baseline=best["baseline_days"],
        df=best["df"],
        peaks={b: band["candidate"] for b, band in bands.items()},
        grids={b: band["sizes"][1] for b, band in bands.items()},
        ties=[
            dict(
                index=v["index"],
                days=v["days"],
                band=b,
                df=bands[b]["df"],
                same=v["mask"] == best["sha256"]["mask"],
            )
            for b in BANDS
            if bands[b]["peak"] == best["peak"]
            for v in bands[b]["ties"]
        ],
        mib={v["arm"]: v["kib"] / 1024 for v in doc["visits"]},
        **{k: {a: costs(clocks[a], pos) for a in ARMS} for pos, k in enumerate(CLOCKS)},
    )


def targets(docs):
    provenance = json.loads((HERE / "provenance.json").read_bytes())
    return [
        record(i, d, t, provenance[t["name"]])
        for i, (d, t) in enumerate(zip(docs, catalog(), strict=True))
    ]


def count(rows, ref=None):
    values = [r["labels"][ref or r["ref"]] for r in rows]
    hits = Counter(v["harmonic"] for v in values)
    passes = [(x["direct"], r["pre"], r["post"]) for x, r in zip(values, rows, strict=True)]
    return dict(
        n=len(rows),
        in_band=sum(0.004 <= v["period"] <= 0.1 for v in values),
        direct=hits[1],
        twice=hits[2],
        four=hits[4],
        missed=hits[None],
        other_tied=sum(not v["direct"] and v["closest_equal"][0] <= 1.0 for v in values),
        pre=sum(r["pre"] for r in rows),
        post=sum(r["post"] for r in rows),
        both=sum(r["pre"] and r["post"] for r in rows),
        kept=sum(direct and a and b for direct, a, b in passes),
        relaxed=sum(direct and b for direct, _, b in passes),
        gained=sum(direct and not a and b for direct, a, b in passes),
    )


def budget(rows, arm, hours):
    """Stop as soon as the next complete target will not fit."""
    require(len(rows) == len(ORDER) and arm in ARMS and hours >= 0, "budget")
    limit = hours * NS_PER_HOUR
    clock = 0
    picked = []
    for i in ORDER:
        cost = rows[i]["cpu"][arm]
        if clock + cost > limit:
            break
        clock += cost
        picked.append(rows[i])
    return dict(
        ns=clock,
        indices=[r["index"] for r in picked],
        hits=count(picked),
        printed=count(picked, "keller"),
    )


def budgets(rows):
    return {str(h): {a: budget(rows, a, h) for a in ARMS} for h in HOURS}


def science(rows):
    subsets = {}
    for table, ref in GROUPS:
        sample = [r for r in rows if r["table"] == table and ref in r["labels"]]
        subsets[f"{table}_{ref}"] = count(sample, ref)
    subsets["all"] = count(rows)
    subsets["all_keller"] = count(rows, "keller")
    subsets["all_burdge"] = count([r for r in rows if "burdge" in r["labels"]], "burdge")
    subsets["bounded"] = count(
        [r for r in rows if r["table"] == "1" and 0.004 <= r["labels"]["keller"]["period"] <= 0.1]
    )
    return subsets


def results(docs):
    rows = targets(docs)
    return dict(
        systems=rows,
        costs=aggregate(rows),
        recovery=science(rows),
        order=ORDER,
        budgets=budgets(rows),
    )
