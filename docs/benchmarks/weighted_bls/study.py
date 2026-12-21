"""Paired searches on the same 33 systems with each exposure's reported error."""

import re
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.bls_objective import study as base
from docs.benchmarks.bls_screen import study as timing
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection.completion import ties
from docs.benchmarks.record_checks import git_sources
from examples.compare_bls_scores import OBJECTIVES

HERE = Path(__file__).resolve().parent
OLD = "5706ec9e4e8d7a92a0aa374beca22709f4fe7e44"
ADDED = "rust/src/bls/unit/weighted.rs"
CHANGED = {"rust/src/bls.rs", "rust/src/bls/unit.rs", "rust/src/bls/unit/arm.rs"}
FILES = (
    *base.FILES,
    ".github/workflows/weighted-bls.yml",
    *(
        "docs/benchmarks/weighted_bls/" + name
        for name in (
            "METHOD.md",
            "PROOF.md",
            "study.py",
            "run.py",
            "worker.py",
            "measure.sh",
            "sources.txt",
        )
    ),
)
HEX = re.compile("[0-9a-f]{64}")


def sources(revision=None):
    package = (HERE / "sources.txt").read_text().splitlines()
    require(package == sorted(set(package)) and ADDED in package, "source list")
    prior = git_sources(OLD, timing.PACKAGE, [p for p in package if p != ADDED])
    if revision:
        hashes = git_sources(revision, FILES, package)
    else:
        hashes = {p: sha(ROOT / p) for p in (*FILES, *package)}
    changed = {p for p in prior if prior[p] != hashes[p]}
    require(changed - {"README.md"} == CHANGED, "isolate the weighted screen")
    return dict(
        count=len(hashes),
        all=digest(canonical(hashes)),
        current=digest(canonical({k: hashes[k] for k in (*timing.PACKAGE, *package)})),
        preview=digest(canonical(prior)),
    )


def plan(objective, shard, practice=False):
    require(objective in OBJECTIVES and type(practice) is bool, "mode")
    require(type(shard) is int and 0 <= shard < timing.SHARDS, "shard")
    indexes = range(shard, len(timing.TARGETS), timing.SHARDS)
    return [[i, timing.PLAN[i]] for i in indexes if not practice or i == shard]


def read(index, practice):
    name = timing.TARGETS[index]
    t, flux, error = base.app.read(base.archive.HERE / "epochs.csv", name)
    if practice:
        t = t * (6.0 / t[-1])
    info = {"eligible": True, "pre": base.app.cuts(flux, error)}
    return base.signals.LightCurve(t, flux, error, info)


def metadata(index, practice, series):
    errors = series[2]
    require(np.all(np.isfinite(errors) & (errors > 0)), "uncertainties")
    return dict(
        index=index,
        case="known",
        name=timing.TARGETS[index],
        info=series.info,
        artificial=practice,
        injection=None,
        fingerprint=digest(np.stack(series[:3])),
        dy=digest(errors),
    )


def prepare(index, practice):
    # Independent replay through the reader used for the unweighted SNR study.
    series, meta = base.prepare(index, "known", practice)
    return series, dict(meta, dy=digest(series[2]))


def check_host(head):
    h = head["host"]
    require(h["python"] == "3.12.16" and len(h["cpus"]) == 1 and h["environment"] == ENV, "host")
    require(h["platform"].startswith("Linux-") and "x86_64" in h["platform"], "platform")
    require(head["features"] == ["avx2", "fma"] and h["model"], "CPU features")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule")
    builds = head["binaries"]
    require(head["previous"] == OLD and set(builds) == set(timing.CANDIDATES), "both builds")
    for k in ("wheel", "native"):
        require(
            len({x[k] for x in builds.values() if HEX.fullmatch(x[k])}) == 2, "distinct artifacts"
        )
    require(head["plan"] == plan(head["objective"], head["shard"], head["practice"]), "order")


def check_band(key, band, series, objective):
    """Independent checks on both objectives and the exact first maximum."""
    t = series.time
    span = float(np.ptp(t))
    lo, hi, *_ = BANDS[key]
    count = int(np.floor((hi / lo - 1.0) / 0.0005 * span)) + 1
    widths = grid(key, 0.0005)[1].tolist()
    require(band["sizes"] == [len(t), count, len(widths)], "full grid")
    require(band["widths"] == widths and band["baseline_days"] == span, "widths and span")
    require(band["df"] == 0.0005 / (hi * span) and band["oversample"] == 10, "spacing")
    require(band["input_sha256"] == digest(np.stack(series[:2])), "input order")
    require(band["objective"] == objective and objective in OBJECTIVES, "objective")
    hashes = band["sha256"]
    require(set(hashes) == {*SCIENCE, "mask"}, "eight fields and mask")
    field = "log_likelihood" if objective == "likelihood" else "depth_snr"
    require(hashes["power"] == hashes[field], "score field")
    require(all(HEX.fullmatch(x) for x in (*hashes.values(), band["state"])), "digests")
    layouts = {k: [[count], [8], "<f8", 1287, "NoneType"] for k in SCIENCE}
    layouts["mask"] = [[len(t)], [1], "|b1", 1287, "NoneType"]
    require(layouts == band["layouts"], "layout")
    ids = ties.indices(band)
    require(0 <= ids[0] <= ids[-1] < count and np.all(np.diff(ids) > 0), "ordered ties")
    periods = ties.tied_trials(key, band, ids)
    tied = band["ties"]
    if type(tied) is dict:
        require(tied["periods_sha256"] == digest(periods), "packed periods")
        ties.memberships(band)
        first = tied["first"]
    else:
        for p, row in zip(periods, tied, strict=True):
            require(row["days"] == p and HEX.fullmatch(row["mask"]), "tie")
        first = tied[0]
    c = band["candidate"]
    require(c["index"] == first["index"] == band["winner"] == ids[0], "first maximum")
    require(c["days"] == first["days"] == periods[0], "period")
    require(c["power"] == band["peak"] > 0 and c["depth"] > 0, "best dip")
    p, center, w = c["days"], c["center"], c["duration"]
    require(0 < w < p, "phase width")
    mask = np.abs((t - center + p / 2) % p - p / 2) < w / 2
    require(first["mask"] == hashes["mask"] == digest(mask), "mask")
    require(c["in_transit"] == band["inside"] == int(mask.sum()), "membership")
    accepted = w <= p / 2 and min(abs(p - x) for x in (0.02, 0.1)) > 0.0005 and band["inside"] >= 5
    require(c["accepted"] is accepted, "selection")
    missing = band["no_fit"]
    require(type(missing) is list and missing == sorted(set(missing)), "ordered no-fit IDs")
    if missing:
        require(all(type(i) is int and 0 <= i < count for i in missing), "no-fit positions")
        require(not np.any(np.isin(ids, missing)), "no missing maximum")


def check_science(doc, series, meta, objective):
    require(canonical(doc["inputs"]) == canonical(meta), "input and errors")
    bands = doc["bands"]
    require(set(bands) == set(BANDS), "two bands")
    for key, band in bands.items():
        check_band(key, band, series, objective)
    require(
        canonical(doc["decision"]) == canonical(base.decision(bands, meta)), "rank and classify"
    )
