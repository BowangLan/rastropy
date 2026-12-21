"""Fixed participants, full grids, SNR selection and admission tests for a paired search."""

import re
from pathlib import Path

import numpy as np

from docs.benchmarks.bls_screen import study as timing
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.eclipse_selection import study as gaia
from docs.benchmarks.eclipse_selection.completion import bridge, ties
from docs.benchmarks.keller_sample import archive, scoring
from docs.benchmarks.record_checks import git_sources
from examples import keller_population as app

HERE = Path(__file__).resolve().parent
OLD = "bbc9e4f602ef00c17d73f287f457ffd6c625b9e0"
PARTS = {"known": timing.SHARDS, "gaia": 22}
STACK = "0a3facdb48fd488e5f7eb3a666278ec3438d7774c2915e86e760ed52cf83dbcd"
FILES = tuple(
    dict.fromkeys(
        (
            *timing.PACKAGE,
            *gaia.FILES,
            "examples/compare_bls_scores.py",
            "docs/benchmarks/period_checks.py",
            "docs/benchmarks/record_checks.py",
            "docs/benchmarks/eclipse_selection/completion/bridge.py",
            "docs/benchmarks/eclipse_selection/completion/ties.py",
            "docs/benchmarks/keller_sample/epochs.csv",
            "docs/benchmarks/keller_sample/burdge.csv",
            "docs/benchmarks/keller_sample/study.py",
            "docs/benchmarks/keller_sample/verify.py",
            "docs/benchmarks/bls_screen/run.py",
            "docs/benchmarks/bls_screen/study.py",
            "docs/benchmarks/snr_screen/PROOF.md",
            ".github/workflows/bls-objective.yml",
            *(
                f"docs/benchmarks/bls_objective/{n}"
                for n in (
                    "study.py",
                    "worker.py",
                    "run.py",
                    "measure.sh",
                    "METHOD.md",
                    "sources.txt",
                )
            ),
        )
    )
)


def sources(revision=None):
    package = (HERE / "sources.txt").read_text().splitlines()
    require(package == sorted(set(package)), "source list")
    if revision:
        hashes = git_sources(revision, FILES, package)
    else:
        hashes = {p: sha(ROOT / p) for p in (*FILES, *package)}
    return dict(
        count=len(hashes),
        all=digest(canonical(hashes)),
        package=digest(canonical({k: hashes[k] for k in (*timing.PACKAGE, *package)})),
    )


def previous():
    package = (HERE / "sources.txt").read_text().splitlines()
    return digest(canonical(git_sources(OLD, timing.PACKAGE, package)))


def plan(group, shard, practice=False):
    require(group in PARTS and type(shard) is int and 0 <= shard < PARTS[group], "job")
    if group == "known":
        indexes = range(shard, len(timing.TARGETS), PARTS[group])
        return [(i, "known", timing.PLAN[i]) for i in indexes if not practice or i == shard]
    items = []
    for i in range(shard, gaia.K, PARTS[group]):
        if practice and i != shard:
            continue
        items.extend((j, k, list(arms)) for j, k, arms in gaia.schedule(i // gaia.GROUP) if i == j)
    return items


def prepare(index, case, practice=False, rows=None):
    if case != "known":
        require(case in signals.CASES, "Gaia scenario")
        if rows is None:
            rows = gaia.rows(index, practice)
        return gaia.inputs(index, case, *rows, practice)
    name = timing.TARGETS[index]
    t, flux, error = app.read(archive.HERE / "epochs.csv", name)
    if practice:
        t = t * (6.0 / t[-1])
    initial = app.cuts(flux, error)
    info = {"eligible": True, "pre": initial}
    series = signals.LightCurve(t, flux, error, info)
    inputs = dict(
        index=index,
        case=case,
        name=name,
        info=info,
        artificial=practice,
        injection=None,
        fingerprint=digest(np.stack(series[:3])),
    )
    return series, inputs


def decision(bands, meta):
    if not bands:
        return None
    if meta["case"] != "known":
        return ties.decide(bands, meta["injection"])
    chosen = scoring.score(meta["name"], ties.first_view(bands))
    for key, b in bands.items():
        if type(b["ties"]) is not dict or b["peak"] != bands[chosen["selected"]]["peak"]:
            continue
        p = ties.tied_trials(key, b, ties.indices(b))
        for row in chosen["labels"].values():
            row["closest_equal"] = [
                min(old, float(np.min(np.abs(1.0 / p - k / row["period"]) / b["df"])))
                for k, old in zip(scoring.HARMONICS, row["closest_equal"], strict=True)
            ]
    return chosen


def check_band(key, b, series):
    t = series.time
    lo, hi, *_ = gaia.GRID[key]
    span = float(np.ptp(t))
    count = int(np.floor((hi / lo - 1.0) / 0.0005 * span)) + 1
    df = 0.0005 / (hi * span)
    _, widths, _ = gaia.grid(key, 0.0005)
    require(b["sizes"] == [len(t), count, len(widths)], "full number of trials")
    require(b["baseline_days"] == span and b["df"] == df and b["widths"] == widths.tolist(), "grid")
    require(b["input_sha256"] == digest(np.stack(series[:2])), "ordered photometry")
    require(b["objective"] == "snr" and b["oversample"] == 10, "search settings")
    hashes = b["sha256"]
    require(set(hashes) == {*SCIENCE, "mask"}, "all eight fields and mask")
    require(hashes["power"] == hashes["depth_snr"], "SNR power")
    for value in (*hashes.values(), b["state"]):
        require(re.fullmatch("[0-9a-f]{64}", value), "SHA-256")
    layouts = {k: [[count], [8], "<f8", 1287, "NoneType"] for k in SCIENCE}
    layouts["mask"] = [[len(t)], [1], "|b1", 1287, "NoneType"]
    require(b["layouts"] == layouts, "all layouts")
    ids = ties.indices(b)
    require(0 <= ids[0] <= ids[-1] < count and np.all(np.diff(ids) > 0), "ordered ties")
    periods = ties.tied_trials(key, b, ids)
    if isinstance(b["ties"], dict):
        require(b["ties"]["periods_sha256"] == digest(periods), "packed periods")
        ties.memberships(b)
        first = b["ties"]["first"]
    else:
        for p, item in zip(periods, b["ties"], strict=True):
            require(p == item["days"] and re.fullmatch("[0-9a-f]{64}", item["mask"]), "tied trial")
        first = b["ties"][0]
    c = b["candidate"]
    require(c["days"] == first["days"] == periods[0], "winning period")
    require(c["index"] == first["index"] == b["winner"] == ids[0], "winning index")
    require(c["power"] == b["peak"] > 0 and c["depth"] > 0, "best dip")
    period, center, duration = c["days"], c["center"], c["duration"]
    require(0 < duration < period, "phase width")
    mask = np.abs((t - center + period / 2) % period - period / 2) < duration / 2
    require(first["mask"] == hashes["mask"] == digest(mask), "first mask")
    require(c["in_transit"] == b["inside"] == int(mask.sum()), "members")
    accept = (
        duration <= period / 2
        and min(abs(period - p) for p in (0.02, 0.1)) > 0.0005
        and b["inside"] >= 5
    )
    require(c["accepted"] is accept, "post-search cuts")
    missing = b["no_fit"]
    require(type(missing) is list and missing == sorted(set(missing)), "ordered no-fit IDs")
    if missing:
        require(all(type(i) is int and 0 <= i < count for i in missing), "no-fit positions")
        require(not np.any(np.isin(ids, missing)), "no missing maximum")


def check_science(doc, series, meta):
    require(canonical(doc["inputs"]) == canonical(meta), "scenario and inputs")
    bands = doc["bands"]
    require(set(bands) == (set(app.BANDS) if series.info["eligible"] else set()), "band coverage")
    for key, b in bands.items():
        check_band(key, b, series)
    require(canonical(doc["decision"]) == canonical(decision(bands, meta)), "rank and classify")


def check_visit(r, arm, doc):
    require(r["arm"] == arm and r["outcome"] == digest(canonical(doc)), "arm and outputs")
    require(
        type(r["pid"]) is int and r["pid"] > 0 and type(r["kib"]) is int and r["kib"] > 0, "worker"
    )
    clocks = r["clocks"]
    require(set(clocks) == {"read", *doc["bands"]}, "clock coverage")
    pairs = [clocks["read"]]
    for band, b in doc["bands"].items():
        part = clocks[band]
        expected = bridge.route(b) if timing.variant(arm) else None
        require(canonical(part["route"]) == canonical(expected), "expected dispatch")
        pairs.extend([part["grid"], part["search"]])
    for p in pairs:
        require(len(p) == 2 and all(type(v) is int and v > 0 for v in p), "elapsed and CPU")


def check_host(head):
    h = head["host"]
    require(h["python"] == "3.12.16" and len(h["cpus"]) == 1 and h["environment"] == ENV, "host")
    require(h["platform"].startswith("Linux-") and "x86_64" in h["platform"], "platform")
    require(head["features"] == ["avx2", "fma"] and h["model"], "CPU features")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule")
    variants = {"current", "preview"} if head["group"] == "known" else {"current"}
    require(set(head["binaries"]) == variants, "builds")
    require(len({b["native"] for b in head["binaries"].values()}) == len(variants), "distinct")
    require(
        head["previous"] == OLD and bool(head["base"]) == ("preview" in variants), "previous tree"
    )
    for binary in head["binaries"].values():
        require(
            all(re.fullmatch("[a-f0-9]{64}", binary[k]) for k in ("wheel", "native")), "artifact"
        )


def check_build(build):
    require(build["profile"] == "release" and build["opt_level"] == "3", "release build")
    require(
        build["target"] == "x86_64-unknown-linux-gnu" and build["kernel_threads"] == 1, "target"
    )
    require(not build["fast_math"] and not build["debug_assertions"], "Rust settings")
