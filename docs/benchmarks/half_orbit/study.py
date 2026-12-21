"""Load the original unrestricted answers. Keep labels out of the constrained solver."""

from collections import Counter
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import grid
from docs.benchmarks.bls_complete import reference
from docs.benchmarks.bls_objective import study as snr
from docs.benchmarks.bls_objective import verify as records
from docs.benchmarks.bls_wide.study import SETTINGS
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.half_orbit import search
from docs.benchmarks.weighted_bls import study as binaries
from examples.keller_population import BANDS

HERE = Path(__file__).resolve().parent
PARTS = {"known": 5, "field": 8}
COUNT = {"known": 33, "field": 64}
TRIALS = {"known": 428_950_215, "field": 4_731_207_631}
WHEEL = "8941a144101c3d65a2e0ad97647442e661bc533349b17139bfdb07ea907bac8a"
NATIVE = "8193eee893ee9a8feb9683cccbdbdc824fd35220affabeaf9d73c5f5d2f3fb8d"
PLAN = "981e0086847a633950d561d40d0a2aa6a98dfa14"


def sequence(group, shard, practice=False):
    require(group in PARTS and type(shard) is int and 0 <= shard < PARTS[group], "job ID")
    cases = ("known",) if group == "known" else signals.CASES
    methods = SETTINGS if group == "known" else binaries.OBJECTIVES
    targets = [shard] if practice else range(shard, COUNT[group], PARTS[group])
    return [[i, case, key] for i in targets for case in cases for key in methods]


def references(group):
    if group == "known":
        stars, _ = reference.recover()
        output = {(i, "known", k): v for (i, k), v in stars.items()}
    else:
        require(group == "field", "population")
        rows, _, _, likelihood = records.read_group("gaia", records.inventory("gaia"))
        output = {}
        for row in rows:
            key = row.index, row.case
            old = likelihood[key].block["science"]
            output[*key, "likelihood"] = old
            output[*key, "snr"] = row.science
    require(
        set(output) == {tuple(job) for h in range(PARTS[group]) for job in sequence(group, h)},
        "complete membership",
    )
    totals = Counter()
    for (_, _, key), item in output.items():
        totals[key] += sum(int(b["sizes"][1]) for b in item["bands"].values())
    require(set(totals.values()) == {TRIALS[group]}, "all original trials")
    return output


def inputs(index, case, practice, fields):
    if case == "known":
        return binaries.prepare(index, practice)
    if practice:
        return snr.prepare(index, case, True)
    name = signals.sources()[index]
    return snr.prepare(index, case, rows=(name, fields[name]))


def policy(group, band, ref):
    """Even a legal band winner gets a full check on the known stars."""
    if not ref["bands"]:
        return "ineligible"
    if group == "known":
        return "complete"
    best = ref["bands"][band]["candidate"]
    return "unchanged" if best["duration"] <= best["days"] / 2 else "subset"


def signature(ref):
    return digest(canonical(ref))


def unchanged(fitter, prior, p, w):
    """A valid first band winner remains first. Check it directly with the new widths."""
    i = prior["winner"]
    require(digest(p) == prior["sha256"]["period"], "archived period grid")
    for sl, allowed in search.region_limits(p, w):
        if sl.start <= i < sl.stop:
            fit, _ = fitter.call(p[i : i + 1], allowed)
            res = fitter.solution(fit, 0, i)
            require(canonical(res["candidate"]) == canonical(prior["candidate"]), "same maximum")
            require(res["mask"] == prior["sha256"]["mask"], "same mask")
            return dict(solution=res)
    raise ValueError("winning period outside grid")


def solve(series, meta, key, ref, api):
    """For a rehearsal, use a complete stock fit as the original reference."""
    group = "known" if meta["case"] == "known" else "field"
    weighted, objective = SETTINGS[key]
    if ref is not None:
        require(canonical(meta) == canonical(ref["inputs"]), "ordered photometry and settings")
    if not meta["info"]["eligible"]:
        require(group == "field" and (ref is None or not ref["bands"]), "previous ineligibility")
        return {}
    bands = {}
    for name in BANDS:
        p, w, df = grid(name, np.ptp(series.time))
        old = None if ref is None else ref["bands"][name]
        if old is not None:
            require(old["df"] == df and old["widths"] == w.tolist(), "grid settings")
        how = "complete" if ref is None else policy(group, name, ref)
        if how == "unchanged":
            f = search.Fitter(series.time, series.flux, None, objective)
            result = unchanged(f, old, p, w)
        else:
            result = search.run(
                series, p, w, objective, weighted, api, old, complete=how == "complete"
            )
        bands[name] = dict(n=len(p), df=float(df), method=how, **result)
        del p
    return bands
