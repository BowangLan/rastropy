"""Paired complete-grid comparisons, preserving machine strata and both repeat controls."""

import csv
import io

import numpy as np

from docs.benchmarks.bls_complete import allocations, study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.keller_sample import analysis as sample
from docs.benchmarks.record_checks import qualify

ARMS = study.ARMS
KEYS = (*study.SETTINGS, "all")
CLOCKS = ("cpu", "wall")
ESTIMATORS = ("sum", "median")
STAGES = ("read", "short_grid", "short", "long_grid", "long")


def draws(stars):
    """Keep the same draws for each job even when other jobs are omitted."""
    ids = np.array(stars)
    shards = sorted({i % study.SHARDS for i in stars})
    require(
        len(stars) and list(stars) == [i for i in range(33) if i % study.SHARDS in shards],
        "whole strata in catalog order",
    )
    original = sample.intervals()
    mask = np.isin(original[0] % study.SHARDS, shards)
    selected = original[:, mask]
    require(selected.shape == (10_000, len(stars)), "resample size")
    local = np.searchsorted(ids, selected)
    require(np.array_equal(ids[local], selected), "sampled indices")
    return local


def paired(times, indices, kind):
    """Sum both bands and all stages per star first. Use the same draws for both controls."""
    require(times.shape == (indices.shape[1], 4) and np.all(times > 0), "four positive clocks")
    a, ac, b, bc = times.T
    estimate = sample.ratios(a, b, indices, kind)
    checks = [sample.ratios(x, y, indices, kind) for x, y in [(a, ac), (b, bc)]]
    decision = qualify(estimate, checks)
    return dict(
        decision=decision,
        controls=checks,
        ratio=None if decision == "Withheld" else estimate,
    )


def observations(machines):
    """One row per process, in run order within each allocation."""
    out = []
    for m in machines:
        for position, v in enumerate(m.get("visits", [])):
            i = v["index"]
            row = dict(
                run=m["run"],
                shard=m["shard"],
                position=position,
                star=study.TARGETS[i],
                index=i,
                setting=v["setting"],
                arm=v["arm"],
                wide=v["wide"],
                kib=v["kib"],
                result=v["outcome"],
            )
            for k in CLOCKS:
                for stage in STAGES:
                    row[f"{stage}_{k}_ns"] = v["timings"][stage][k]
                row[k + "_ns"] = sum(v["timings"][s][k] for s in STAGES)
            out.append(row)
    return out


def table(rows):
    s = io.StringIO()
    csv_out = csv.DictWriter(s, fieldnames=list(rows[0]), lineterminator="\n")
    csv_out.writeheader()
    csv_out.writerows(rows)
    return s.getvalue().encode()


def units(rows):
    records = {(r["index"], r["setting"], r["arm"]): r for r in rows}
    stars = sorted({k[0] for k in records})
    require(
        len(records) == len(rows)
        and set(records) == {(i, k, a) for i in stars for k in study.SETTINGS for a in ARMS},
        "one observation per star, setting and arm",
    )
    require(
        all(r["shard"] == r["index"] % study.SHARDS for r in rows), "same allocation for every star"
    )
    return stars, records


def estimates(rows):
    stars, records = units(rows)
    indices = draws(stars)
    output = {}
    for key in KEYS:
        settings = study.SETTINGS if key == "all" else (key,)
        group = {}
        for clock in CLOCKS:
            field = clock + "_ns"
            times = np.array(
                [[sum(records[i, k, a][field] for k in settings) for a in ARMS] for i in stars],
                dtype=np.int64,
            )
            stats = {kind: paired(times, indices, kind) for kind in ESTIMATORS}
            group[clock] = dict(
                totals=dict(zip(ARMS, times.sum(axis=0).tolist(), strict=True)), **stats
            )
        group["kib"] = {
            a: max(records[i, k, a]["kib"] for i in stars for k in settings) for a in ARMS
        }
        output[key] = group
    return dict(stars=stars, observations=len(rows), settings=output)


def qualify_setting(full, jobs, setting):
    """Only a stable improvement of the full CPU total can advance the proposal."""
    require(setting in study.SETTINGS, "one scientific setting")
    if full is None:
        return False
    require(full["stars"] == list(range(33)), "complete sample")
    require(
        [j["stars"] for j in jobs] == [list(range(i, 33, study.SHARDS)) for i in range(5)],
        "all five jobs",
    )
    rows = [v["settings"][setting]["cpu"] for v in [full, *jobs]]
    if rows[0]["sum"]["decision"] != "Faster":
        return False
    return all(r[k]["decision"] != "Slower" for r in rows for k in ESTIMATORS)


def compare(initial, extra):
    groups = allocations.groups(initial, extra)
    records = observations(initial + extra)
    enrolled = [m for m in initial + extra if m["hardware"]["eligible"]]
    require(len(records) == sum(len(m["visits"]) for m in enrolled), "visit inventory")
    jobs = {m["shard"]: estimates(observations([m])) for m in enrolled}
    results = {}
    for key, group in groups.items():
        results[key] = estimates(observations(group)) if len(group) > 1 else jobs[group[0]["shard"]]
    full = results.get("combined")
    selected = {k: qualify_setting(full, list(jobs.values()), k) for k in study.SETTINGS}
    return dict(
        groups=results, jobs={str(i): v for i, v in jobs.items()}, candidates=selected
    ), records
