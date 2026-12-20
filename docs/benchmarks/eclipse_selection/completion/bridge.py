"""Supplementary checks on the original implementation when some trials have no fit."""

from itertools import combinations
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls.core import BoxLeastSquaresResults

from benchmarks.keller_bls import grid
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import study
from docs.benchmarks.eclipse_selection.completion import ties
from docs.benchmarks.eclipse_selection.signals import CASES

HERE = Path(__file__).resolve().parent
ORIGINAL = "057cbbbfa929a635291c3f5e36ee74b3af823906"
FILES = (
    ".github/workflows/eclipse-completion.yml",
    *(
        f"docs/benchmarks/eclipse_selection/completion/{file}"
        for file in ("README.md", "measure.sh", "worker.py", "run.py", "bridge.py", "ties.py")
    ),
)
SOURCE = dict(
    files=330, combined="813fd49e6a211b77dc0f66e503ed281cd3ba3dce5286f9012028c3234fd46ea3"
)
NATIVE = [1, 0, 1, True]
DELEGATED = [0, 1, 0, True]


def identities(folder):
    """The original wheel and study inputs are pinned separately from this runner."""
    package = (study.HERE / "sources.txt").read_text().splitlines()
    original = folder / "original"
    files = {
        p: sha(original / p if p in package or "/" not in p else ROOT / p)
        for p in (*study.FILES, *package)
    }
    require(dict(files=len(files), combined=digest(canonical(files))) == SOURCE, "source drift")
    for path in package:
        if path.startswith("src/"):
            require(sha(folder / "site" / path[4:]) == files[path], path)
    return dict(
        original=SOURCE,
        revision=ORIGINAL,
        supplement={name: sha(ROOT / name) for name in FILES},
        readme=sha(original / "README.md"),
    )


def schedule(index, start):
    require(type(index) is int and 0 <= index < study.K, "target")
    require(type(start) is int and 0 <= start < len(CASES), "scenario")
    return [s for s in study.schedule(index // study.GROUP) if s[0] == index][start:]


def defined(output, inputs):
    """Canonicalize only undefined fields on private comparison copies after timing."""
    result, k, mask = output
    require(
        type(result) is BoxLeastSquaresResults and set(result) == {"objective", *SCIENCE}, "fields"
    )
    periods = inputs[2]
    arrays = [result[key] for key in SCIENCE]
    for value in arrays:
        require(
            type(value) is np.ndarray
            and value.dtype == np.float64
            and value.shape == periods.shape,
            "shape",
        )
        require(value.strides == (8,) and value.flags.num == 1287 and value.base is None, "layout")
        require(not any(np.shares_memory(value, arg) for arg in inputs), "input alias")
    require(not any(np.shares_memory(a, b) for a, b in combinations(arrays, 2)), "output alias")
    require(arrays[0].tobytes() == periods.tobytes(), "grid")
    require(
        0 < result.power[k] < np.inf and k == int(np.argmax(result.power)), "finite first maximum"
    )
    missing = np.isneginf(result.power)
    valid = ~missing
    require(np.all(valid == np.isfinite(result.power)), "invalid power")
    ids = np.flatnonzero(missing).tolist()
    if not ids:
        return output, ids
    values = arrays[:2]
    for a in arrays[2:]:
        canonical_field = np.full_like(a, -np.inf)
        np.copyto(canonical_field, a, where=valid)
        values.append(canonical_field)
    return (BoxLeastSquaresResults(result.objective, *values), k, mask), ids


def route(result):
    return DELEGATED if result["no_fit"] else NATIVE


def check_band(series, band, result, refit=False):
    peaks = ties.indices(result)
    if type(result["ties"]) is dict:
        ties.check_large(series, band, result, peaks, refit)
    ids = result["no_fit"]
    require(
        type(ids) is list and ids == sorted(set(ids)) and all(type(i) is int for i in ids),
        "no-fit index",
    )
    if ids:
        require(0 <= ids[0] <= ids[-1] < result["sizes"][1], "no-fit range")
        require(not np.any(np.isin(ids, peaks)), "missing winner")
        if refit:
            periods, widths, _ = grid(band, np.ptp(series.time))
            model = BoxLeastSquares(series.time, series.flux)
            fits = model.power(
                periods[ids], widths, method="fast", objective="likelihood", oversample=10
            )
            require(np.isneginf(fits.power).all(), "reference has a valid fit")


def check_visit(sample, arm, science):
    # Independently require the original timing fields and all state checks.
    require(sample["arm"] == arm and sample["pid"] > 0, "arm")
    require(sample["outcome"] == digest(canonical(science)), "outcome")
    require(type(sample["kib"]) is int and sample["kib"] > 0, "RSS")
    require(set(sample["clocks"]) == set(science["bands"]), "bands")
    for band, c in sample["clocks"].items():
        require(set(c) == {"grid", "search", "route"}, "clocks")
        expected = route(science["bands"][band]) if arm == "rust" else None
        require(canonical(c["route"]) == canonical(expected), "dispatch")
        for key in ("grid", "search"):
            require(len(c[key]) == 2 and all(type(v) is int and v > 0 for v in c[key]), "clock")


def verify(doc, index, start, refit=False):
    require(doc["complete"] is True and doc["index"] == index and doc["start"] == start, "record")
    require(doc["sources"]["original"] == SOURCE and doc["sources"]["revision"] == ORIGINAL, "base")
    require(doc["sources"]["supplement"] == {k: sha(ROOT / k) for k in FILES}, "code")
    require(doc["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
    b = doc["build"]
    require(
        b["profile"] == "release" and b["opt_level"] == "3" and b["kernel_threads"] == 1, "build"
    )
    require(not b["debug_assertions"] and not b["fast_math"], "arithmetic")
    pids = set()
    rows = study.rows(index, False)
    for block, (i, case, order) in zip(doc["pairs"], schedule(index, start), strict=True):
        series, meta = study.inputs(i, case, *rows, False)
        science = block["science"]
        ties.check_science(science, series, meta)
        for band, value in science["bands"].items():
            check_band(series, band, value, refit)
        for sample, arm in zip(block["visits"], order, strict=True):
            check_visit(sample, arm, science)
            require(sample["pid"] not in pids, "process reuse")
            pids.add(sample["pid"])
