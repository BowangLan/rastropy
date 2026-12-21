"""Read all measured subsets, reconstruct the grids and verify winners with Astropy."""

import argparse
import json
import math
import warnings
from collections import Counter

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_resolution import study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.record_checks import git_sources
from examples.keller_population import candidate

REVISION = "fc051676874638669e4c0e48df51dcc29111845a"
RUN = 50707649220
JOBS = (
    156470749380,
    156470749489,
    156470749343,
    156470749316,
    156470749257,
    156470749365,
    156470749016,
    156470749333,
    156470749433,
    156470749550,
    156470749293,
)
SOURCES = dict(
    files=384, combined="8204f7d03a674905aa78a6817145e0c58753a27554dc92a211ff92df8a6a6792"
)
HASHES = ()
RELEASE = "b6811fd329935f35aeb3ea7221e571f1f678d418"
GUARD = "rust/src/timeseries_fp.rs"
GUARD_SHA = "f16367b67e6e1d6e50c3c956ca679c5bbffed29a05c6138ebc59c4e79e79eb84"


def check_sources():
    """Reproduce the run's 384 file digest and separately check the complete release tree."""
    names = (study.HERE.parent / "bls_screen/sources.txt").read_text().splitlines()
    # The older source list predates one ARM guard. Never rewrite the measured manifest.
    package = sorted([*names, GUARD])
    files = git_sources(REVISION, study.FILES, package)
    require(files[GUARD] == GUARD_SHA, "extra guard")
    recorded = {k: v for k, v in files.items() if k != GUARD}
    require(
        dict(files=len(recorded), combined=digest(canonical(recorded))) == SOURCES,
        "source manifest",
    )
    build = ("Cargo.toml", "Cargo.lock", "build.rs", "pyproject.toml")
    release = git_sources(RELEASE, build, package)
    require(release == git_sources(REVISION, build, package), "release sources")


def periods(band, span, slot, indexes=None):
    """Form indices on the finest grid first. Every fourth index belongs to this call."""
    low, high = (100.0, 250.0) if band == "short" else (10.0, 100.0)
    step = 0.0005 / ((1 / low) * span)
    # For these two bands (b/a - 1) / 0.0005 is exactly integral in binary64.
    end = math.floor((3000 if band == "short" else 18000) * span * 4)
    if indexes is None:
        quarter = np.arange(slot, end + 1, 4, dtype=np.float64)
    else:
        quarter = np.asarray([i * 4 + slot for i in indexes], dtype=np.float64)
        require(np.all((quarter >= 0) & (quarter <= end)), "trial index")
    quarter *= step / 4
    quarter += low
    np.minimum(quarter, high, out=quarter)
    np.reciprocal(quarter, out=quarter)
    return quarter


def recheck(t, flux, band, slot, record, *, grids):
    fit, no_fit = record["fit"], record["no_fit"]
    model = BoxLeastSquares(t, flux)
    span = float(t[-1] - t[0])
    width = 0.0005 * 10 ** (0.1 * np.arange(8 if band == "short" else 13))
    require(fit["widths"] == width.tolist(), "duration grid")
    if grids:
        full = periods(band, span, slot)
        require(len(full) == fit["sizes"][1] and np.all(full[:-1] > full[1:]), "grid order")
        require(digest(full) == fit["sha256"]["period"], "period bytes")
        state = snapshot(model, t, flux, full, width)[0]
        require(digest(canonical(state)) == fit["state"], "model and inputs")
        del full
    ties = fit["ties"]
    p = periods(band, span, slot, [r["index"] for r in ties] + no_fit)
    require(p[: len(ties)].tolist() == [r["days"] for r in ties], "maxima periods")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        y = model.power(p, width, objective="likelihood", method="fast", oversample=10)
        require(
            math.isfinite(fit["peak"]) and np.all(y.power[: len(ties)] == fit["peak"]), "peak power"
        )
        require(np.all(np.isneginf(y.power[len(ties) :])), "invalid trial")
        for pos, row in enumerate(ties):
            mask = model.transit_mask(t, p[pos], y.duration[pos], y.transit_time[pos])
            require(digest(mask) == row["mask"], "maximum membership")
            if pos == 0:
                expected = candidate((y, pos, mask)) | {"index": row["index"]}
                require(canonical(expected) == canonical(fit["candidate"]), "first maximum")
    return len(ties), len(no_fit)


def replay(doc, grids=False):
    t, flux, _ = study.photometry(doc["index"], doc["practice"])
    counter = Counter()
    for band in study.app.BANDS:
        for s in range(4):
            record = doc["records"][f"{band}{s}"]
            tied, missing = recheck(t, flux, band, s, record, grids=grids)
            counter.update(
                calls=1,
                trials=record["fit"]["sizes"][1],
                maxima=tied,
                no_fit=missing,
                delegated=int(missing > 0),
            )
    return counter


def read(index, *, expected=None):
    require(type(index) is int and 0 <= index < 33, "target")
    raw = (study.HERE / f"density{index:02d}.json").read_bytes()
    require(digest(raw) == (HASHES[index] if expected is None else expected), "record digest")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "encoding")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "hosted run")
    require(doc["features"] == ["avx2", "fma"] and doc["sources"] == SOURCES, "implementation")
    study.verify(doc, index)
    return doc


def coverage(docs):
    require(len(JOBS) == len(set(JOBS)) == study.PARTS, "jobs")
    require(len(docs) == 33 and [r["name"] for r in docs] == list(study.TARGETS), "targets")
    require(sum(d["initial"]["epochs"] for d in docs) == 20_879, "observations")
    for shard in range(study.PARTS):
        subset = docs[shard :: study.PARTS]
        require(len(subset) == 3 and all(d["shard"] == shard for d in subset), "partition")
        for k in ("host", "stack", "build", "wheel"):
            require(all(d[k] == subset[0][k] for d in subset), f"different {k}")
    for q, slots in study.app.SLOTS.items():
        totals = tuple(
            sum(d["records"][f"{band}{s}"]["fit"]["sizes"][1] for d in docs for s in slots)
            for band in study.app.BANDS
        )
        require(totals == study.TOTALS[q], "period counts")


def all_records(*, git=False, refit=False, grids=False):
    require(len(HASHES) == len(set(HASHES)) == 33, "complete measurement")
    if git:
        check_sources()
    docs = [read(i) for i in range(33)]
    coverage(docs)
    if refit or grids:
        print(dict(sum((replay(d, grids=grids) for d in docs), Counter())))
    return docs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="verify all 384 files at the measured commit")
    p.add_argument(
        "--refit", action="store_true", help="repeat every tied maximum and undefined fit"
    )
    p.add_argument(
        "--grids", action="store_true", help="also reconstruct and hash every trial period"
    )
    results = all_records(**vars(p.parse_args()))
    print(len(results), "stars and", sum(len(d["visits"]) for d in results), "visits verified")
