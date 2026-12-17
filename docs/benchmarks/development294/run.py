"""Four-arm FITS trials on Kepler-69 light curves and HESS DL3 DR1 observations."""

import argparse
import json
import os
import platform
import resource
import subprocess
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from archive import acquire, digest
from astropy.io.fits import ColDefs, Header
from astropy.stats import PointMeasures
from qualify import array, check, dispatch, require, stamp

import rastropy as r
from benchmarks.kepler_clipping import kepler_inputs
from examples.hess_table_audit import audit
from examples.kepler_blocks import read_flux, save, segment
from rastropy import _native

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TIERS = {"smoke": (1, 1), "medium": (2, 4), "large": (5, 32), "super": (17, 105)}
ORDERS = ["ABCD"] + ["ABDC", "BCAD", "CDBA", "DACB"] * 3
SOURCES = [
    "examples/kepler_blocks.py",
    "examples/hess_table_audit.py",
    "benchmarks/kepler_clipping.py",
    "src/rastropy/_fits_columns.py",
    "src/rastropy/_fits_image.py",
    "src/rastropy/stats/_events.py",
    "rust/src/fits_columns.rs",
    "rust/src/measure_blocks.rs",
    "rust/src/lib.rs",
    "src/rastropy/_config.py",
    "Cargo.lock",
    "uv.lock",
    *[
        "docs/benchmarks/development294/" + f
        for f in ("archive.py", "run.py", "qualify.py", "METHOD.md", "measure.sh")
    ],
]


def clock():
    return time.perf_counter_ns(), time.process_time_ns()


def duration(t, end):
    return [b - a for a, b in zip(t, end, strict=True)]


def bindings():
    return (
        ColDefs._init_from_table,
        ColDefs._init_from_array,
        vars(Header)["fromstring"],
        PointMeasures.fit,
    )


def trial(family, files, path, arm, expected_bindings, warmup):
    with (
        warnings.catch_warnings(record=True) as seen,
        r.capture_dispatch() if warmup else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        if family == "kepler":
            start = clock()
            with r.accelerate_fits_columns() if arm == "D" else nullcontext():
                series = read_flux(files)
            ready = clock()
            with r.accelerate_bayesian_blocks() if arm in "CD" else nullcontext():
                edges = segment(series)
            save(edges, path)
            end = clock()
            observed = dict(series=[array(a) for a in series], edges=array(edges))
            timing = dict(whole=duration(start, end), read=duration(start, ready))
        else:
            scope = {
                "A": nullcontext,
                "B": nullcontext,
                "C": r.accelerate_fits_columns,
                "D": r.accelerate_fits,
            }[arm]
            start = clock()
            with scope():
                rows = audit(files, path)
            end = clock()
            observed = dict(
                rows=stamp(rows),
                events=sum(row["events"] for row in rows),
                response_cells=sum(
                    row[key + "_cells"] for row in rows for key in ("aeff", "edisp", "psf")
                ),
            )
            timing = dict(whole=duration(start, end))
    require(not seen, str(seen[:2]))
    require(bindings() == expected_bindings, "class binding changed")
    observed["product"] = digest(path)
    path.unlink()
    return dict(
        arm=arm,
        timing=timing,
        output=observed,
        counts=dispatch(calls) if warmup else None,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def measure(family, files, destination, smoke):
    initial = bindings()
    evidence = check(files)
    require(bindings() == initial, "leak during qualification")
    rounds = []
    expected = None
    for i, order in enumerate(ORDERS[:1] if smoke else ORDERS):
        row = []
        for arm in order:
            result = trial(family, files, destination, arm, initial, i == 0)
            observed = result["output"]
            if expected is None:
                expected = observed
            require(observed == expected, "changed result")
            if i == 0:
                ops = {key[0]: key[3] for key in result["counts"] if key[1] == "rust"}
                require(
                    ops.get("fits.columns", 0)
                    == (
                        evidence["tables"]
                        if (arm == "D" or (family == "hess" and arm == "C"))
                        else 0
                    ),
                    "column dispatch",
                )
                require(
                    ops.get("stats.bayesian_blocks", 0) == int(family == "kepler" and arm in "CD"),
                    "segmentation dispatch",
                )
                require(arm not in "AB" or not result["counts"], "stock dispatch")
            row.append(result)
        rounds.append(dict(warmup=i == 0, samples=row))
        print(family, i, order, [x["timing"]["whole"][0] for x in row], flush=True)
    return dict(evidence=evidence, rounds=rounds)


def inputs(kepler_dir, folder, tier):
    k, h = TIERS[tier]
    quarters = [Path(v["path"]) for v in list(kepler_inputs(kepler_dir).values())[:k]]
    all_paths = acquire(folder)
    crab = [p for p in all_paths if p.stem[-11:-5] in {"023523", "023526", "023559", "023592"}]
    require(len(crab) == 4, "Crab observations")
    files = (crab + [p for p in all_paths if p not in crab])[:h]
    return {"hess": files, "kepler": quarters}


def main(kepler_dir, folder, tier, out):
    affinity = sorted(os.sched_getaffinity(0))
    require(len(affinity) == 1, "one CPU required")
    require(
        all(
            os.environ[k + "_NUM_THREADS"] == "1"
            for k in ("OPENBLAS", "OMP", "MKL", "NUMEXPR", "RAYON")
        ),
        "thread settings",
    )
    paths = inputs(kepler_dir, folder, tier)

    def hashes():
        return {p.name: digest(p) for values in paths.values() for p in values}

    info = dict(
        tier=tier,
        inputs=hashes(),
        affinity=affinity,
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip(),
        run=os.environ.get("GITHUB_RUN_ID"),
        sources={p: digest(ROOT / p) for p in SOURCES},
        binary=digest(Path(_native.__file__)),
        platform=platform.platform(),
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        versions=[platform.python_version(), astropy.__version__, np.__version__],
    )
    results = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for family, files in paths.items():
            results[family] = measure(family, files, Path(tmp) / "product.ecsv", tier == "smoke")
    require(hashes() == info["inputs"], "input mutation")
    with out.open("x") as fp:
        json.dump(dict(info=info, results=results), fp, sort_keys=True, allow_nan=False, indent=1)
        fp.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kepler", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tier", choices=TIERS)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    main(args.kepler, args.folder, args.tier, args.out)
