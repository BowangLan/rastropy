"""Recover the four original full-grid Astropy results for each star.

The unweighted likelihood measurement predates the packing of ties and
the addition of the explicit no-fit list. It stores per-period truth
labels as well. Remove only those annotations and preserve all array
fingerprints, state, reported solutions, candidate flags and tie masks.
"""

from collections import Counter
from copy import deepcopy

import numpy as np

from docs.benchmarks.bls_complete import study
from docs.benchmarks.bls_objective import verify as snr
from docs.benchmarks.bls_screen import verify as likelihood
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.weighted_bls import verify as weighted

DENSE = 426_930_321
PILOT = study.pilot
POP = study.population


def likelihood_bands(doc):
    bands = deepcopy(doc["bands"])
    for b in bands.values():
        require(b["objective"] == "likelihood" and b["true"] is None, "observational data")
        for k in ("truth", "true", "recovered"):
            del b[k]
        require(type(b["ties"]) is list, "original ties")
        for row in b["ties"]:
            del row["steps"]
        require("no_fit" not in b, "original format")
        # Original measurements required finite fields everywhere.
        b["no_fit"] = []
    return bands


def reconcile(raw, series, info, setting):
    """Match the format of the full trial from the three prior experiments."""
    weigh, objective = PILOT.SETTINGS[setting]
    if setting == "likelihood":
        require(
            raw["initial"] == info["info"]["pre"] and raw["name"] == info["name"], "initial cuts"
        )
        bands = likelihood_bands(raw)
    else:
        expected = info if weigh else {k: v for k, v in info.items() if k != "dy"}
        require(canonical(expected) == canonical(raw["inputs"]), "series metadata")
        bands = raw["bands"]
    counts = study.dimensions(series, setting)
    for k, b in bands.items():
        require(b["sizes"][1] == counts[k][0] and b["no_fit"] == [], "all defined")
    result = dict(inputs=info, bands=bands, counts=counts, weighted=weigh, decision=raw["decision"])
    POP.check_science(result, series, info, objective)
    return result


def verify_trials(series, solutions, *, grids, refit):
    """Check the entire common period axis once, then refit ties at every setting."""
    n = Counter()
    for k in PILOT.BANDS:
        old = solutions["likelihood"]["bands"][k]
        if grids:
            p, w, df = PILOT.grid(k, float(np.ptp(series.time)))
            require(digest(p) == old["sha256"]["period"] and df == old["df"], "period digest")
            for weigh in (False, True):
                counts = [len(p), study.dense_count(series, p, w, weigh)]
                for key, (use, _) in PILOT.SETTINGS.items():
                    if use == weigh:
                        require(solutions[key]["counts"][k] == counts, "dense path")
            del p
        states = {}
        for setting, s in solutions.items():
            band = s["bands"][k]
            require(band["sha256"]["period"] == old["sha256"]["period"], "trial order")
            require(band["input_sha256"] == old["input_sha256"], "ordered photometry")
            require(band["widths"] == old["widths"] and band["df"] == old["df"], "grid definition")
            use = s["weighted"]
            require(states.setdefault(use, band["state"]) == band["state"], "same model")
            if refit:
                args = series if use else (series.time, series.flux, None)
                n[setting] += weighted.refit(args, k, band, all_ties=True)
        require(states[True] != states[False], "weight choices")
    return n


def recover(*, git=False, grids=False, refit=False):
    if git:
        snr.source_check()
        weighted.source_check()
    controls = likelihood.all_records(git=git)
    sources = {"likelihood": {i: r["science"] for i, r in enumerate(controls)}}
    hashes = snr.inventory("known")
    whashes = weighted.inventory()
    batches = {k: [] for k in study.SETTINGS[1:]}
    for j in range(study.SHARDS):
        batches["snr"].extend(snr.read("known", j, hashes[f"known{j:02d}"]).records)
        for score in POP.OBJECTIVES:
            batch = weighted.read(score, j, whashes[f"{score}{j:02d}"])
            batches["weighted_" + score].extend(batch.records)
    for setting, rows in batches.items():
        require(sorted(r.index for r in rows) == list(range(33)), "33 references")
        sources[setting] = {r.index: r.science for r in rows}
    reference = {}
    totals, counts, maxima, rechecked = Counter(), Counter(), Counter(), Counter()
    for i, name in enumerate(study.TARGETS):
        series, info = POP.prepare(i, False)
        require(info == POP.metadata(i, False, series) and info["name"] == name, "catalog order")
        panels = {}
        for setting in study.SETTINGS:
            record = reconcile(sources[setting][i], series, info, setting)
            for k, (all_trials, dense) in record["counts"].items():
                totals[setting] += all_trials
                counts[setting] += dense
                maxima[setting] += len(POP.ties.indices(record["bands"][k]))
            panels[setting] = record
            reference[i, setting] = record
        rechecked.update(verify_trials(series, panels, grids=grids, refit=refit))
    require(len(reference) == 132, "complete searches")
    require(
        set(totals.values()) == {study.TRIALS} and set(counts.values()) == {DENSE}, "period counts"
    )
    require(not refit or rechecked == maxima, "maximum replay")
    return reference, dict(
        trials=dict(totals), dense=dict(counts), maxima=dict(maxima), rechecked=dict(rechecked)
    )


if __name__ == "__main__":
    print(recover(git=True, grids=True, refit=True)[1])
