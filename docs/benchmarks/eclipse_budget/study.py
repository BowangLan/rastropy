"""Schedule and independent verification for a complete CSV-to-CSV observing program."""

import csv
import io
import random
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import BANDS
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import signals, study
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.record_checks import git_sources
from examples import ztf_eclipses as app

HERE = Path(__file__).resolve().parent
BATCHES = 8
PASSES = (2, 5, 33, 41, 42, 44, 52)
RANK = [*PASSES, *(i for i in range(study.K) if i not in PASSES)]
SEED = 3922026
POLICIES = ("stock_screen", "stock_all", "rust_screen", "rust_all")
ARMS = (*POLICIES, *(name + "_repeat" for name in POLICIES))
PACKAGE = HERE.parent / "bls_screen/sources.txt"
FILES = tuple(
    dict.fromkeys(
        (
            *study.FILES,
            "LICENSE",
            "README.md",
            ".github/workflows/eclipse-budget.yml",
            "docs/benchmarks/record_checks.py",
            "docs/benchmarks/bls_screen/sources.txt",
            "docs/benchmarks/eclipse_selection/completion/bridge.py",
            "docs/benchmarks/eclipse_selection/completion/ties.py",
            "examples/ztf_eclipses.py",
            *(
                f"docs/benchmarks/eclipse_budget/{name}"
                for name in (
                    "measure.sh",
                    "METHOD.md",
                    "study.py",
                    "run.py",
                    "worker.py",
                )
            ),
        )
    )
)


def schedule():
    """A single balanced eight-row Williams square across runners."""
    rng = random.Random(SEED)
    arms = list(ARMS)
    rng.shuffle(arms)
    plan = [[arms[(i + j) % 8] for j in (0, 1, 7, 2, 6, 3, 5, 4)] for i in range(8)]
    rng.shuffle(plan)
    require(all(Counter(row) == Counter(arms) for row in zip(*plan, strict=True)), "positions")
    require(
        Counter(v for row in plan for v in pairwise(row)) == Counter(permutations(arms, 2)),
        "neighbors",
    )
    return plan


PLAN = schedule()


def indices(batch):
    require(type(batch) is int and 0 <= batch < BATCHES, "batch number")
    return sorted(RANK[batch::BATCHES])


def sources(revision=None):
    paths = PACKAGE.read_text().splitlines()
    if revision is None:
        files = {p: sha(ROOT / p) for p in (*FILES, *paths)}
    else:
        files = git_sources(revision, FILES, paths)
    return dict(files=len(files), combined=digest(canonical(files)))


def fixture():
    random = np.random.default_rng(SEED)
    rows = {}
    for index in range(8):
        n = 110
        t = np.sort(random.uniform(0, 0.34, n))
        magnitude = random.normal(18, 0.015, n)
        if index == 3:
            magnitude[::12] += 0.56
        rows[str(1000 + index)] = [
            dict(expid=i, hjd=2459000 + float(time), filtercode="zr", mag=float(mag), magerr=0.05)
            for i, (time, mag) in enumerate(zip(t, magnitude, strict=True))
        ]
    return rows


def targets(batch, smoke):
    ids = indices(batch)
    if smoke:
        return fixture()
    curves = signals.load()
    names = signals.sources()
    return {names[i]: curves[names[i]] for i in ids}


def table(rows, fields):
    text = io.StringIO(newline="")
    out = csv.DictWriter(text, fields, extrasaction="ignore", lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return text.getvalue().encode("ascii")


def data(curves):
    return table(
        [dict(row, Source=name) for name, rows in curves.items() for row in rows], app.FIELDS
    )


def known(batch, smoke, curves):
    reference = {}
    for i, (name, rows) in zip(indices(batch), curves.items(), strict=True):
        if smoke:
            t, f, e = app.series(rows)
            pre = app.bls.cuts(f, e)
        else:
            signal = signals.assign(i, rows)
            curve = signals.prepare(rows, i, "observed", signal)
            t, f, e = curve[:3]
            pre = curve.info["pre"]
            require(pre["accepted"] == (i in PASSES), "preselection")
        reference[name] = (rows, t, f, pre)
    return reference


def check_band(name, b, t, flux, info):
    params = info["candidate"]
    step = 0.0005 / (BANDS[b][1] * float(np.ptp(t)))
    low, high = BANDS[b][:2]
    n = int(np.floor((high / low - 1) / 0.0005 * float(np.ptp(t)))) + 1
    require(info["periods"] == n and 0 < info["maxima"] <= n, "grid size")
    require(0 <= info["no_fit"] <= n - info["maxima"], "undefined fits")
    require(0 <= params["index"] < n, "winner")
    days = 1.0 / min(1.0 / low, 1.0 / high + step * params["index"])
    require(params["days"] == days and 0 < params["power"] < np.inf, "winning period")
    require(info["input"] == digest(np.stack([t, flux])), name)
    mask = np.abs((t - params["center"] + days / 2) % days - days / 2) < params["duration"] / 2
    require(info["mask"] == digest(mask) and params["in_transit"] == int(mask.sum()), "membership")
    post = 0 < params["duration"] <= days / 2 and min(abs(days - p) for p in (0.02, 0.1)) > 0.0005
    require(params["accepted"] is (post and params["in_transit"] >= 5), "post cuts")
    require(set(info["arrays"]) == set(SCIENCE), "all arrays")
    require(info["arrays"]["power"] == info["arrays"]["log_likelihood"], "likelihood")
    for h in (*info["arrays"].values(), info["state"], info["ties"], info["missing"]):
        require(re.fullmatch("[a-f0-9]{64}", h), "digest")
    return mask


def check_target(row, bands, reference, screen):
    name = row["Source"]
    rows, t, f, pre = reference[name]
    expected = dict(
        Source=name,
        epochs=len(rows),
        origin_hjd=float(rows[0]["hjd"]),
        preselected=pre["accepted"],
        **{k: pre[k] for k in ("variance_ratio", "skew", "faint")},
    )
    if screen and not pre["accepted"]:
        require(not bands and row == dict(**expected, status="skipped", periods=0), "skipped curve")
        return
    require(set(bands) == set(app.bls.BANDS), "both period ranges")
    masks = {k: check_band(name, k, t, f, info) for k, info in bands.items()}
    selected = max(app.bls.BANDS, key=lambda k: bands[k]["candidate"]["power"])
    best = bands[selected]["candidate"]
    expected.update(
        status="lead" if best["accepted"] else "rejected",
        band=selected,
        periods=sum(r["periods"] for r in bands.values()),
        days=best["days"],
        center_days=best["center"],
        duration_days=best["duration"],
        depth_mag=best["depth"],
        power=best["power"],
        in_transit=best["in_transit"],
        maxima=sum(r["maxima"] for r in bands.values() if r["candidate"]["power"] == best["power"]),
        no_fit=sum(r["no_fit"] for r in bands.values()),
        exposure_ids=" ".join(str(rows[i]["expid"]) for i in np.flatnonzero(masks[selected])),
    )
    require(canonical(expected) == canonical(row), "candidate row")


def check_outcome(out, reference, screen):
    require([r["Source"] for r in out["rows"]] == list(reference), "source order")
    require(digest(table(out["rows"], app.SUMMARY)) == out["file"], "output CSV")
    require(
        set(out["bands"])
        == {n for n, (_, _, _, p) in reference.items() if not screen or p["accepted"]},
        "selected targets",
    )
    for row in out["rows"]:
        check_target(row, out["bands"].get(row["Source"], {}), reference, screen)


def verify_visit(visit, arm, outcome):
    require(visit["arm"] == arm and visit["pid"] > 0 and visit["kib"] > 0, "visit")
    require(visit["digest"] == digest(canonical(outcome)), "mismatched result")
    expected = {}
    for name, pair in outcome["bands"].items():
        expected[name] = {
            b: (bridge.DELEGATED if x["no_fit"] else bridge.NATIVE)
            if arm.startswith("rust")
            else None
            for b, x in pair.items()
        }
    require(canonical(visit["routes"]) == canonical(expected), "dispatch")
    for clock in ("wall", "cpu"):
        values = visit[clock]
        require(
            set(values) == {"total", "audit", "work"}
            and all(type(n) is int for n in values.values()),
            "clock fields",
        )
        require(0 < values["work"] == values["total"] - values["audit"], "elapsed work")
        require(values["audit"] > 0 if expected else values["audit"] == 0, "audit cost")


def verify(doc, batch, smoke=False):
    require(doc["batch"] == batch and doc["smoke"] is smoke and doc["complete"] is True, "run")
    require(doc["order"] == PLAN[batch], "order")
    require(doc["host"]["environment"] == ENV and len(doc["host"]["cpus"]) == 1, "environment")
    require(doc["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "versions")
    require(doc["build"]["profile"] == "release" and doc["build"]["opt_level"] == "3", "release")
    require(
        doc["build"]["kernel_threads"] == 1
        and not doc["build"]["fast_math"]
        and not doc["build"]["debug_assertions"],
        "flags",
    )
    curves = targets(batch, smoke)
    require(doc["input"] == digest(data(curves)), "observations")
    reference = known(batch, smoke, curves)
    require(set(doc["outcomes"]) == {"screen", "all"}, "both strategies")
    for key, out in doc["outcomes"].items():
        check_outcome(out, reference, key == "screen")
    screened, full = (doc["outcomes"][k] for k in ("screen", "all"))
    for name, item in screened["bands"].items():
        require(canonical(item) == canonical(full["bands"][name]), "strategy changed a shared fit")
    require(len({v["pid"] for v in doc["visits"]}) == len(ARMS), "process reuse")
    for arm, visit in zip(PLAN[batch], doc["visits"], strict=True):
        verify_visit(visit, arm, doc["outcomes"][arm.split("_")[1]])
