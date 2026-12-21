"""Balance and check the same 66 local searches without using evaluation data."""

import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_resolution import study as previous
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_budget.study import table
from docs.benchmarks.eclipse_grid.study import ARMS, SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.record_checks import git_sources
from examples import ztf_update as app

HERE = Path(__file__).resolve().parent
SEED = 3952026
PRACTICE = "J1637+4917"
RUST = previous.RUST
INPUT = (
    HERE.parent / "keller_sample/epochs.csv",
    HERE.parent / "bls_resolution/later.csv.xz",
    HERE / "seeds.csv",
)
FITS = ("refined", "updated")
FILES = tuple(
    dict.fromkeys(
        (
            *previous.FILES,
            "examples/ztf_eclipses.py",
            "examples/ztf_update.py",
            "docs/benchmarks/bls_resolution/later.csv.xz",
            "docs/benchmarks/eclipse_update/sample.py",
            "docs/benchmarks/bls_resolution/later.py",
            "docs/benchmarks/eclipse_budget/study.py",
            "docs/benchmarks/eclipse_budget/worker.py",
            "docs/benchmarks/bls_resolution/run.py",
            ".github/workflows/eclipse-update.yml",
            *(
                f"docs/benchmarks/eclipse_update/{f}"
                for f in (
                    "METHOD.md",
                    "seeds.csv",
                    "run.py",
                    "study.py",
                    "worker.py",
                    "measure.sh",
                    "sources.txt",
                )
            ),
        )
    )
)


def sources(revision=None):
    package = (HERE / "sources.txt").read_text().splitlines()
    if revision is None:
        data = {name: sha(ROOT / name) for name in (*FILES, *package)}
    else:
        data = git_sources(revision, FILES, package)
    return dict(files=len(data), combined=digest(canonical(data)))


def schedule():
    rng = np.random.default_rng(SEED)
    orders = [list(ARMS)]
    for _ in range(2):
        ids = rng.permutation(4)
        matrix = [[ARMS[ids[(i + j) % 4]] for j in (0, 1, 3, 2)] for i in range(4)]
        block = [matrix[k] for k in rng.permutation(4)]
        require(all(set(column) == set(ARMS) for column in zip(*block, strict=True)), "placement")
        require(
            Counter(pair for row in block for pair in pairwise(row))
            == Counter(permutations(ARMS, 2)),
            "order",
        )
        orders.extend(block)
    return orders


def checked_grid(band, seed, span):
    lo, hi, *_ = app.BANDS[band]
    radius = 1280 if band == "short" else 12800
    spacing = 0.0005 / (hi * span)
    last = int((3000 if band == "short" else 18000) * span * 64)
    left = max(0, seed * 64 - radius)
    right = min(last, seed * 64 + radius)
    frequency = np.arange(left, right + 1) / 64 * spacing + 1.0 / hi
    periods = 1 / np.minimum(1 / lo, frequency)
    require(periods[seed * 64 - left] == 1 / min(1 / lo, 1 / hi + seed * spacing), "seed missing")
    return left, spacing / 64, periods


def check_fit(g, rows, band, seed, span):
    t, y, e = app.series(rows)
    model = BoxLeastSquares(t, y)
    first, step, p = checked_grid(band, seed, span)
    _, widths, _ = app.grid(band, 0.001)
    require(g["periods"] == len(p) and g["arrays"]["period"] == digest(p), "local periods")
    require(g["input"] == digest(np.stack([t, y])), "data")
    require(g["state"] == digest(canonical(snapshot(model, t, y, p, widths)[0])), "model")
    require(set(g["arrays"]) == set(SCIENCE), "field set")
    require(g["arrays"]["log_likelihood"] == g["arrays"]["power"], "score")
    require(
        all(
            re.fullmatch("[0-9a-f]{64}", h) for h in (*g["arrays"].values(), g["mask"], g["masks"])
        ),
        "checksums",
    )
    for ids, count, dig in (("indices", "maxima", "ties"), ("invalid", "no_fit", "missing")):
        group = g[ids]
        require(all(type(i) is int and 0 <= i < len(p) for i in group), "period indices")
        require(len(group) == g[count] and group == sorted(set(group)), "trial list")
        require(digest(np.asarray(group, dtype="<i8")) == g[dig], "indices digest")
    require(g["indices"] and not set(g["indices"]).intersection(g["invalid"]), "maxima")
    c = g["candidate"]
    k = c["index"]
    require(k == g["indices"][0] and p[k] == c["days"] and 0 < c["power"] < np.inf, "first peak")
    mask = model.transit_mask(t, c["days"], c["duration"], c["center"])
    require(int(mask.sum()) == c["in_transit"] and digest(mask) == g["mask"], "exposure membership")
    post = (
        c["duration"] <= 0.5 * c["days"]
        and abs(c["days"] - 0.02) > 0.0005
        and abs(c["days"] - 0.1) > 0.0005
        and mask.sum() >= 5
    )
    require(post == c["accepted"], "post cuts")
    return dict(
        band=band,
        seed=seed,
        epochs=len(t),
        origin_hjd=float(rows[0]["hjd"]),
        initial=app.bls.cuts(y, e)["accepted"],
        periods=len(p),
        first_index=first,
        frequency_index=first + k,
        grid_step=step,
        days=c["days"],
        center_days=c["center"],
        duration_days=c["duration"],
        depth_mag=c["depth"],
        power=c["power"],
        in_transit=c["in_transit"],
        post=c["accepted"],
        maxima=g["maxima"],
        no_fit=g["no_fit"],
        exposure_ids=" ".join(rows[j]["expid"] for j in np.flatnonzero(mask)),
    )


def check_result(result, practice=False):
    names = app.read_seeds(INPUT[2], PRACTICE if practice else None)
    require(list(names) == ([PRACTICE] if practice else list(previous.TARGETS)), "seed order")
    a, b = (app.read_rows(path, names) for path in INPUT[:2])
    verified = []
    require(set(result["bands"]) == set(names), "all subjects")
    for name, (band, index) in names.items():
        pair = result["bands"][name]
        require(set(pair) == set(FITS), "two local fits")
        span = float(a[name][-1]["hjd"]) - float(a[name][0]["hjd"])
        for key, rows in zip(FITS, (a[name], a[name] + b[name]), strict=True):
            fit = check_fit(pair[key], rows, band, index, span)
            verified.append(dict(name=name, fit=key, **fit))
    require(canonical(verified) == canonical(result["rows"]), "CSV rows")
    require(digest(table(verified, app.OUTPUT)) == result["file"], "CSV bytes")
    if not practice:
        require(sum(x["periods"] for x in verified) == 1_597_506, "all trials")
        require(sum(x["epochs"] for x in verified) == 20_879 + 56_896, "all exposures")


def check_visit(visit, arm, result):
    require(visit["arm"] == arm and visit["kib"] > 0 and visit["pid"] > 0, "process")
    require(visit["digest"] == digest(canonical(result)), "changed outputs")
    for k in ("wall", "cpu"):
        v = visit[k]
        require(all(type(t) is int and t > 0 for t in v.values()), "positive clocks")
        require(v["audit"] + v["work"] == v["total"], "clock accounting")
    expected = {
        name: {key: bridge.route(g) if arm in RUST else None for key, g in pair.items()}
        for name, pair in result["bands"].items()
    }
    require(visit["routes"] == expected, "route")
    require(visit["native"] == (previous.NATIVE if arm in RUST else None), "native library")


def verify(doc, practice=False):
    require(doc["practice"] is practice and doc["complete"] is True, "completion")
    machine = doc["host"]
    require(machine["python"] == "3.12.16" and machine["environment"] == ENV, "host")
    require(len(machine["cpus"]) == 1 and "x86_64" in machine["platform"], "affinity")
    require(
        machine["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    require(
        digest(canonical(doc["stack"])) == previous.STACK and doc["wheel"] == previous.WHEEL,
        "stack",
    )
    settings = doc["build"].copy()
    require(settings.pop("jackknife_variance_lanes") in (4, 8), "CPU features")
    require(digest(canonical(settings)) == previous.BUILD, "native build settings")
    require(doc["inputs"] == [sha(f) for f in INPUT], "measurements")
    check_result(doc["outcome"], practice)
    visits = doc["visits"]
    pairs = schedule()[:1] if practice else schedule()
    require(doc["order"] == pairs, "prescribed order")
    require(len({v["pid"] for v in visits}) == len(visits) == len(pairs) * 4, "fresh processes")
    for index, v in enumerate(visits):
        require(v["round"] == index // 4 and v["position"] == index % 4, "visit order")
        check_visit(v, pairs[index // 4][index % 4], doc["outcome"])
