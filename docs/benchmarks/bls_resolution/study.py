"""The fixed full-grid comparison. Validate the design and all matched visits."""

import re
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import ARMS, SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import study as related
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.keller_sample import archive
from docs.benchmarks.keller_sample.scoring import labels
from docs.benchmarks.keller_sample.study import TARGETS
from docs.benchmarks.keller_sample.verify import read as previous
from docs.benchmarks.record_checks import git_sources
from examples import ztf_resolution as app

HERE = Path(__file__).resolve().parent
SEED, PARTS = 3942026, 11
RUST = frozenset(("rust", "repeat"))
ALL = (*ARMS, "extra")
STACK = "0a3facdb48fd488e5f7eb3a666278ec3438d7774c2915e86e760ed52cf83dbcd"
BUILD = "d19fe778eb36f9a11d1564356e30436c758de4807a5620a8e7d2f25b1c9e6e1d"
WHEEL = "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c"
NATIVE = "f2a0bc58d4d4f357a201a4d10ce4f343a9c16e614db60629c1a737f177a5c5c0"
TOTALS = {
    1: (61_278_615, 367_671_600),
    2: (122_557_212, 735_343_180),
    4: (245_114_405, 1_470_686_339),
}
FILES = tuple(
    dict.fromkeys(
        (
            *related.FILES,
            "docs/benchmarks/period_checks.py",
            "docs/benchmarks/record_checks.py",
            "docs/benchmarks/eclipse_selection/completion/bridge.py",
            "docs/benchmarks/eclipse_selection/completion/ties.py",
            "docs/benchmarks/keller_sample/epochs.csv",
            "docs/benchmarks/keller_sample/burdge.csv",
            "docs/benchmarks/keller_sample/study.py",
            "docs/benchmarks/keller_sample/verify.py",
            "docs/benchmarks/keller_sample/scoring.py",
            *(f"docs/benchmarks/keller_sample/target{i:02d}.json" for i in range(33)),
            "docs/benchmarks/bls_screen/sources.txt",
            "docs/releases/preview-20261221-b6811fd/SHA256SUMS",
            "examples/ztf_resolution.py",
            ".github/workflows/bls-resolution.yml",
            *(
                f"docs/benchmarks/bls_resolution/{name}"
                for name in ("METHOD.md", "measure.sh", "worker.py", "study.py", "run.py")
            ),
        )
    )
)


def sources(revision=None):
    package = (HERE.parent / "bls_screen/sources.txt").read_text().splitlines()
    if revision is None:
        files = {name: sha(ROOT / name) for name in (*FILES, *package)}
    else:
        files = git_sources(revision, FILES, package)
    return dict(files=len(files), combined=digest(canonical(files)))


def schedule():
    rng = np.random.default_rng(SEED)
    order = []
    for _ in range(9):
        ids = rng.permutation(4)
        square = [[ARMS[ids[(i + j) % 4]] for j in (0, 1, 3, 2)] for i in range(4)]
        order.extend([square[k] + ["extra"] for k in rng.permutation(4)])
    return order[: len(TARGETS)]


PLAN = schedule()


def slots(arm):
    require(arm in ALL, "unknown visit")
    if arm == "extra":
        return 1, 2, 3
    return app.SLOTS[4 if arm in RUST else 1]


def keys(arm):
    return [f"{band}{k}" for band in app.BANDS for k in slots(arm)]


def photometry(index, practice):
    t, y, err = app.original.read(archive.HERE / "epochs.csv", TARGETS[index])
    if practice:
        t = t * (6.0 / t[-1])
    return t, y, err


def verify_record(index, band, slot, record, t, flux):
    fit, missing = record["fit"], record["no_fit"]
    n = len(t)
    span = float(np.ptp(t))
    step = 0.0005 / ((0.01 if band == "short" else 0.1) * span)
    expected = app.size(band, span, slot)
    require(fit["sizes"] == [n, expected, 8 if band == "short" else 13], "lengths")
    require(fit["baseline_days"] == span and fit["df"] == step, "spacing")
    require(fit["true"] is None and fit["truth"] == labels(TARGETS[index])["keller"], "label")
    require(fit["input_sha256"] == digest(np.stack([t, flux])), "photometry")
    require(fit["oversample"] == 10 and fit["objective"] == "likelihood", "likelihood")
    layout = {key: [[expected], [8], "<f8", 1287, "NoneType"] for key in SCIENCE}
    layout["mask"] = [[n], [1], "|b1", 1287, "NoneType"]
    require(fit["layouts"] == layout and set(fit["sha256"]) == set(layout), "layout")
    for h in (fit["state"], *fit["sha256"].values()):
        require(re.fullmatch("[a-f0-9]{64}", h), "hash")
    require(fit["sha256"]["power"] == fit["sha256"]["log_likelihood"], "objective")
    ids = [r["index"] for r in fit["ties"]]
    require(ids == sorted(set(ids)) and 0 <= ids[0] <= ids[-1] < expected, "tied peaks")
    require(missing == sorted(set(missing)) and not set(ids).intersection(missing), "no-fit trials")
    require(all(type(k) is int and 0 <= k < expected for k in missing), "no-fit indices")
    for row in fit["ties"]:
        require(row["steps"] == abs(1 / row["days"] - 1 / fit["truth"]) / step, "offset")
    first = fit["ties"][0]
    require(fit["recovered"] is (first["steps"] <= 1), "score")
    c = fit["candidate"]
    require(c["power"] == fit["peak"] > 0 and c["days"] == first["days"], "candidate")
    require(
        c["index"] == fit["winner"] == first["index"] and c["in_transit"] == fit["inside"], "winner"
    )
    require(fit["sha256"]["mask"] == first["mask"], "mask")


def validate_times(pair):
    require(
        isinstance(pair, list) and len(pair) == 2 and all(type(n) is int and n > 0 for n in pair),
        "clock",
    )


def select(records, arm):
    fits = {key: records[key]["fit"]["candidate"] for key in keys(arm)}
    return app.winner(fits, slots(arm))


def verify_visit(visit, arm, records):
    require(visit["arm"] == arm and visit["order"] == keys(arm), "visit order")
    require(visit["native"] == (NATIVE if arm in RUST else None), "implementation")
    require(all(type(visit[k]) is int and visit[k] > 0 for k in ("pid", "peak_kib")), "process")
    require(set(visit["subsets"]) == set(keys(arm)), "subset coverage")
    for key, row in visit["subsets"].items():
        validate_times(row["grid"])
        validate_times(row["search"])
        require(row["digest"] == digest(canonical(records[key])), "output fingerprint")
        route = bridge.route(records[key]) if arm in RUST else None
        require(row["route"] == route, "dispatch")
    validate_times(visit["read"])
    validate_times(visit["select"])
    require(visit["winner"] == select(records, arm), "first peak")


def verify(doc, index, practice=False):
    require(type(index) is int and 0 <= index < len(TARGETS), "index")
    require(doc["complete"] is True and doc["practice"] is practice, "completion")
    require(doc["name"] == TARGETS[index] and doc["index"] == index, "source")
    require(doc["shard"] == index % PARTS and doc["order"] == PLAN[index], "schedule")
    require(digest(canonical(doc["stack"])) == STACK, "reference")
    require(doc["wheel"] == WHEEL, "wheel")
    build = doc["build"].copy()
    require(build.pop("jackknife_variance_lanes") in (4, 8), "lanes")
    require(digest(canonical(build)) == BUILD, "build identity")
    machine = doc["host"]
    require(machine["python"] == "3.12.16" and machine["environment"] == ENV, "environment")
    require(machine["platform"].startswith("Linux-") and "x86_64" in machine["platform"], "OS")
    require(len(machine["cpus"]) == 1 and machine["model"], "CPU")
    require(
        machine["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "helper"
    )
    t, flux, error = photometry(index, practice)
    require(doc["initial"] == app.original.cuts(flux, error), "cuts")
    records = doc["records"]
    require(set(records) == set(keys("rust")), "all grids")
    prior = None if practice else previous(index)["science"]
    for band in app.BANDS:
        for slot in app.SLOTS[4]:
            fit = records[f"{band}{slot}"]
            verify_record(index, band, slot, fit, t, flux)
            if prior is not None and slot == 0:
                require(
                    not fit["no_fit"] and canonical(fit["fit"]) == canonical(prior["bands"][band]),
                    "original record",
                )
    require(len({v["pid"] for v in doc["visits"]}) == len(ALL), "fresh processes")
    for visit, arm in zip(doc["visits"], PLAN[index], strict=True):
        verify_visit(visit, arm, records)
