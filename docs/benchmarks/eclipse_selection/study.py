"""Fixed schedules and invariants for a paired, two-band eclipse search."""

import re

import numpy as np

from benchmarks.keller_bls import BANDS as GRID
from benchmarks.keller_bls import grid
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection.sample import HERE, K
from docs.benchmarks.eclipse_selection.signals import CASES, DEPTH, assign, load, prepare, sources
from examples.keller_population import BANDS

ARMS = ("stock", "rust")
GROUP = 4
SHARDS = K // GROUP
FILES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "build.rs",
    "uv.lock",
    ".github/workflows/eclipse-selection.yml",
    "benchmarks/__init__.py",
    "benchmarks/keller_bls.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/eclipse_grid/study.py",
    "docs/benchmarks/eclipse_grid/worker.py",
    "docs/benchmarks/eclipse_grid/run.py",
    "docs/benchmarks/keller_sample/archive.py",
    "docs/benchmarks/keller_sample/targets.csv",
    "docs/benchmarks/keller_sample/worker.py",
    "docs/benchmarks/keller_sample/scoring.py",
    "examples/keller_population.py",
    *(
        f"docs/benchmarks/eclipse_selection/{name}"
        for name in (
            "sample.py",
            "signals.py",
            "phases.py",
            "study.py",
            "run.py",
            "worker.py",
            "selection.json",
            "epochs.csv.xz",
            "METHOD.md",
            "measure.sh",
            "sources.txt",
        )
    ),
)


def identity(smoke=False):
    paths = (HERE / "sources.txt").read_text().splitlines()
    require(paths == sorted(set(paths)), "source list")
    ignored = ("epochs.csv.xz", "selection.json") if smoke else ()
    hashes = {name: sha(ROOT / name) for name in (*FILES, *paths) if not name.endswith(ignored)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def schedule(shard):
    require(type(shard) is int and 0 <= shard < SHARDS, "shard")
    return [
        (index, case, ARMS if (index + c) % 2 == 0 else ARMS[::-1])
        for index in range(GROUP * shard, GROUP * (shard + 1))
        for c, case in enumerate(CASES)
    ]


def fixture(index):
    """Artificial six-day test of all stages. It contains no catalog observations."""
    random = np.random.default_rng([8923892, index])
    t = np.r_[0.0, np.sort(random.uniform(0, 6, 102)), 6.0]
    return [
        dict(
            expid=i,
            filtercode=("zr", "zg")[i % 2],
            hjd=float(x + 2458200),
            mjd=float(x + 58199.5),
            exptime=30,
            mag=float(z + 18 + (i % 2) * 0.7),
            magerr=0.04,
            catflags=0,
            limitmag=17.0 if index == 0 else 21.0,
        )
        for i, (x, z) in enumerate(zip(t, random.normal(0, 0.04, len(t)), strict=True))
    ]


def rows(index, smoke):
    if smoke:
        return "fixture", fixture(index)
    name = sources()[index]
    return name, load()[name]


def inputs(index, case, name, data, smoke):
    signal = assign(index, data)
    series = prepare(data, index, case, signal)
    meta = dict(
        name=name,
        index=index,
        case=case,
        artificial=smoke,
        info=series.info,
        injection=signal._asdict() if case in DEPTH else None,
        fingerprint=None,
    )
    if series.info["eligible"]:
        meta["fingerprint"] = digest(np.stack([series.time, series.flux, series.error]))
    return series, meta


def decide(bands, signal):
    """First maximum at full precision. Secondary labels never replace that answer."""
    selected = max(BANDS, key=lambda k: bands[k]["peak"])
    best = bands[selected]
    hit = best["candidate"]
    winner = hit["days"]
    ties = [
        (v["days"], b["df"]) for b in bands.values() if b["peak"] == best["peak"] for v in b["ties"]
    ]
    result = dict(selected=selected, post=hit["accepted"], maxima=len(ties))
    if signal is not None:
        period = signal["period"]
        offsets = [abs(1.0 / winner - k / period) / best["df"] for k in (1.0, 0.5, 2.0)]
        closest = min(abs(1.0 / p - 1.0 / period) / step for p, step in ties)
        result.update(
            steps=offsets[0],
            double_period_steps=offsets[1],
            half_period_steps=offsets[2],
            closest_tied_steps=closest,
            direct=offsets[0] <= 1.0,
            recovered=offsets[0] <= 1.0 and hit["accepted"],
        )
    return result


def check_band(band, result, series):
    lo, hi, *_ = GRID[band]
    span = float(np.ptp(series.time))
    m = int(np.floor((hi / lo - 1.0) / 0.0005 * span)) + 1
    step = 0.0005 / (hi * span)
    _, widths, _ = grid(band, 0.0005)
    n = len(series.time)
    require(result["sizes"] == [n, m, len(widths)], "number of trials")
    require(result["baseline_days"] == span and result["df"] == step, "spacing")
    require(result["widths"] == widths.tolist(), "durations")
    require(result["objective"] == "likelihood" and result["oversample"] == 10, "BLS settings")
    require(result["input_sha256"] == digest(np.stack(series[:2])), "time or flux changed")
    hashes = result["sha256"]
    require(set(hashes) == {*SCIENCE, "mask"}, "output fields")
    require(hashes["power"] == hashes["log_likelihood"], "likelihood")
    for value in (*hashes.values(), result["state"]):
        require(re.fullmatch("[a-f0-9]{64}", value), "digest")
    layouts = {k: [[m], [8], "<f8", 1287, "NoneType"] for k in SCIENCE}
    layouts["mask"] = [[n], [1], "|b1", 1287, "NoneType"]
    require(result["layouts"] == layouts, "layouts")
    equal = result["ties"]
    ids = [s["index"] for s in equal]
    require(ids and ids == sorted(set(ids)) and 0 <= ids[0] <= ids[-1] < m, "maxima")
    for k in equal:
        expected = 1.0 / min(1.0 / lo, 1.0 / hi + k["index"] * step)
        require(expected == k["days"], "trial position")
        require(re.fullmatch("[a-f0-9]{64}", k["mask"]), "tied mask")
    first = equal[0]
    candidate = result["candidate"]
    require(first["index"] == result["winner"] == candidate["index"], "winner")
    p = candidate["days"]
    require(p == first["days"] and first["mask"] == hashes["mask"], "winning solution")
    require(candidate["power"] == result["peak"] > 0, "peak score")
    inside = candidate["in_transit"]
    require(inside == result["inside"] and 0 <= inside <= n, "mask population")
    hp = p / 2
    distances = abs((series.time - candidate["center"] + hp) % p - hp)
    mask = distances < candidate["duration"] / 2
    require(int(mask.sum()) == inside and digest(mask) == hashes["mask"], "mask reconstruction")
    passed = (
        0 < candidate["duration"] <= p / 2
        and abs(p - 0.02) > 0.0005
        and abs(p - 0.1) > 0.0005
        and inside >= 5
    )
    require(candidate["accepted"] is passed, "post cuts")


def check_science(science, series, meta):
    require(canonical(science["inputs"]) == canonical(meta), "wrong curve, cuts or injection")
    bands = science["bands"]
    if not meta["info"]["eligible"]:
        require(meta["case"] == "limit4" and bands == {} and science["decision"] is None, "skip")
        return
    require(set(bands) == set(BANDS), "missing search")
    for key, result in bands.items():
        check_band(key, result, series)
    require(
        canonical(science["decision"]) == canonical(decide(bands, meta["injection"])), "decision"
    )


def check_visit(sample, arm, science):
    require(sample["arm"] == arm and sample["pid"] > 0, "arm")
    require(sample["outcome"] == digest(canonical(science)), "agreement")
    require(type(sample["kib"]) is int and sample["kib"] > 0, "peak RSS")
    clocks = sample["clocks"]
    require(set(clocks) == set(science["bands"]), "clock coverage")
    for value in clocks.values():
        require(set(value) == {"grid", "search", "route"}, "scope")
        route = [1, 0, 1, True] if arm == "rust" else None
        require(canonical(value["route"]) == canonical(route), "dispatch")
        for name in ("grid", "search"):
            v = value[name]
            require(len(v) == 2 and all(type(x) is int and x > 0 for x in v), "timing")


def verify(doc, shard, *, smoke=False):
    require(doc["complete"] is True and doc["shard"] == shard, "complete shard")
    require(doc["artificial"] is smoke, "use of artificial fixtures")
    build = doc["build"]
    require(build["profile"] == "release" and not build["fast_math"], "release")
    require(not build["debug_assertions"] and build["opt_level"] == "3", "optimization")
    require(build["kernel_threads"] == 1, "single CPU")
    require(doc["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
    seen = set()
    curves = {}
    for block, (index, case, order) in zip(doc["pairs"], schedule(shard), strict=True):
        if index not in curves:
            curves[index] = rows(index, smoke)
        series, meta = inputs(index, case, *curves[index], smoke)
        science = block["science"]
        check_science(science, series, meta)
        for sample, arm in zip(block["visits"], order, strict=True):
            check_visit(sample, arm, science)
            require(sample["pid"] not in seen, "reused process")
            seen.add(sample["pid"])
