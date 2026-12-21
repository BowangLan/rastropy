"""Check the full local update study, including a separate Astropy refit option."""

import argparse
import hashlib
import json
import warnings
from collections import Counter

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_update import sample, study
from docs.benchmarks.record_checks import git_sources

REVISION = "ba5b0c8da8e68d42647a3ec9f4f03066840dee7e"
RELEASE = "b6811fd329935f35aeb3ea7221e571f1f678d418"
RUN, JOB = 50714472703, 156492312336
SOURCES = dict(
    files=400, combined="60d033a530d862971a78d81dff845a63412f57807f9b05a1349bb9aacfd5e3a7"
)
SHA = "1a1b6624eea7fb0538bae8bb03218eb461e2eddb5eb7747475d9adfbbf174f54"


def check_sources():
    require(study.sources(REVISION) == SOURCES, "400-file snapshot")
    package = (study.HERE / "sources.txt").read_text().splitlines()
    build = ("Cargo.toml", "Cargo.lock", "build.rs", "pyproject.toml")
    require(
        git_sources(RELEASE, build, package) == git_sources(REVISION, build, package),
        "public release sources",
    )


def refit(rows, band, seed, span, saved):
    """Recompute every array, maximum mask and no-fit position from the photometry."""
    t, y, _ = study.app.series(rows)
    _, _, p = study.checked_grid(band, seed, span)
    w = 0.0005 * 10 ** (0.1 * np.arange(8 if band == "short" else 13))
    model = BoxLeastSquares(t, y)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = model.power(p, w, method="fast", objective="likelihood", oversample=10)
    require(result.objective == "likelihood" and set(result) == {*SCIENCE, "objective"}, "fields")
    invalid = np.flatnonzero(np.isneginf(result.power))
    maxima = np.flatnonzero(result.power == np.max(result.power))
    require(invalid.tolist() == saved["invalid"] and maxima.tolist() == saved["indices"], "indices")
    for field in SCIENCE:
        value = result[field]
        require(value.shape == p.shape and value.dtype == p.dtype, "shape and dtype")
        if invalid.size and field not in ("period", "power"):
            value = value.copy()
            value[invalid] = -np.inf
        require(digest(value) == saved["arrays"][field], field)
    checksum = hashlib.sha256()
    for k in maxima:
        mask = model.transit_mask(t, p[k], result.duration[k], result.transit_time[k])
        checksum.update(mask)
        if k == maxima[0]:
            c = study.app.bls.candidate((result, int(k), mask))
            require(canonical(c) == canonical(saved["candidate"]), "candidate")
    require(checksum.hexdigest() == saved["masks"], "all tied masks")
    return Counter(
        calls=1,
        trials=len(p),
        missing=len(invalid),
        maxima=len(maxima),
        delegated=int(invalid.size > 0),
    )


def replay(outcome, practice=False):
    seeds = study.app.read_seeds(sample.SEEDS, study.PRACTICE if practice else None)
    early, later = (study.app.read_rows(p, seeds) for p in study.INPUT[:2])
    counter = Counter()
    for name, (band, seed) in seeds.items():
        a = early[name]
        span = float(a[-1]["hjd"]) - float(a[0]["hjd"])
        for key, rows in (("refined", a), ("updated", a + later[name])):
            counter.update(refit(rows, band, seed, span, outcome["bands"][name][key]))
        print(name, counter, flush=True)
    return counter


def verify(doc):
    require(doc["host"]["revision"] == REVISION and doc["sources"] == SOURCES, "implementation")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "run identity")
    require(sample.SEEDS.read_bytes() == sample.seeds(), "discovery peaks")
    study.verify(doc)
    for v in doc["visits"]:
        for clock in ("wall", "cpu"):
            require(set(v[clock]) == {"work", "total", "audit"}, "clock parts")


def read(*, git=False, full=False):
    if git:
        check_sources()
    raw = (study.HERE / "updated.json").read_bytes()
    require(digest(raw) == SHA, "study checksum")
    doc = json.loads(raw)
    require(canonical(doc) + b"\n" == raw, "encoding")
    verify(doc)
    if full:
        count = replay(doc["outcome"])
        require(count["calls"] == 66 and count["trials"] == 1_597_506, "trial count")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="check measured and release Git trees")
    cli.add_argument("--full", action="store_true", help="recompute all trial fits in Astropy")
    doc = read(**vars(cli.parse_args()))
    print(len(doc["visits"]), "visits and", len(doc["outcome"]["rows"]), "fits per visit")
