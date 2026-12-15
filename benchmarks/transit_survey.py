"""Repeat a grid of public Astropy transit searches on real ZTF photometry."""

import argparse
import hashlib
import json
import os
import random
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from .ztf import PINNED_REFERENCE, iter_ztf_batches

ROOT = Path(__file__).resolve().parents[1]
TIERS = {"medium": 1, "large": 8, "super": 32}
ARMS = ("stock", "control", "previous", "current")
ROUNDS = 8
SEED = 20261219
TRIALS = 2048
THREADS = (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
)


def digest(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def schedule(tier):
    # Each arm occupies each order position twice after the correctness run.
    rng = random.Random(SEED + TIERS[tier])
    yield from ((0, arm) for arm in ARMS)
    for block in range(ROUNDS // 4):
        arms = list(ARMS)
        rng.shuffle(arms)
        for i, offset in enumerate(rng.sample(range(4), 4)):
            for arm in arms[offset:] + arms[:offset]:
                yield 4 * block + i + 1, arm


def select(arrays, number):
    """The first eligible r-band objects, in file order. Keep visit order."""
    valid = arrays["valid"] & (arrays["filterid"] == 2)
    rows = arrays["object_row"][valid]
    curves = []
    for row, count in zip(*np.unique(rows, return_counts=True), strict=True):
        if count < 64:
            continue
        mask = valid & (arrays["object_row"] == row)
        obs = np.array([arrays[k][mask] for k in ("hmjd", "mag", "magerr")], dtype="<f8")
        curves.append((int(arrays["objectid"][mask][0]), obs))
        if len(curves) == number:
            return curves
    raise ValueError("insufficient qualifying r-band objects in the first batch")


def prepare(path, folder):
    if digest(path) != PINNED_REFERENCE["sha256"]:
        raise ValueError("unexpected ZTF file")
    first = next(iter_ztf_batches(path, row_groups=[0], batch_objects=4096))
    curves = select(first.arrays, max(TIERS.values()))
    np.savez(folder / "stars.npz", **{str(key): values for key, values in curves})
    if len(dict(curves)) != len(curves):
        raise ValueError("duplicate source identifiers")
    return [[key, obs.shape[1]] for key, obs in curves]


def grid():
    from astropy import units as u

    return np.linspace(1.0, 10.0, TRIALS) * u.day, np.array([5.0, 10.0, 20.0, 40.0, 80.0]) * u.min


def counts(lengths):
    periods, durations = grid()
    durations = durations.to_value("day")
    step = durations.min() / 10
    wrap = np.ceil(periods.value / step).astype("i8")
    widths = np.floor(durations / step + 0.5).astype("i8")
    return dict(
        targets=len(lengths),
        observations=sum(lengths),
        trials=len(lengths) * len(periods),
        sample_period_pairs=sum(lengths) * len(periods),
        reference_windows=int((wrap[:, None] + 11 - widths).sum()) * len(lengths),
        sparse_periods=sum(int(np.count_nonzero(wrap >= 32 * n)) for n in lengths),
    )


def search(curves):
    from astropy import units as u
    from astropy.timeseries import BoxLeastSquares

    periods, durations = grid()
    results = []
    for key, (times, mag, sigma) in curves:
        flux = 10.0 ** (-0.4 * (mag - np.median(mag)))
        errors = flux * (np.log(10.0) * 0.4) * sigma
        t = times * u.day
        model = BoxLeastSquares(t, flux, dy=errors)
        result = model.power(
            periods, durations, objective="likelihood", method="fast", oversample=10
        )
        k = int(np.argmax(result.power))
        args = result.period[k], result.duration[k], result.transit_time[k]
        mask = model.transit_mask(t, *args)
        fitted = model.model(t, *args)
        results.append((key, k, result, mask, fitted))
    return results


def state(results):
    """Include all periodogram fields, masks, models and the selected index."""
    h = hashlib.sha256()
    peaks = []
    for key, k, result, mask, fitted in results:
        h.update(repr((key, k, type(result), tuple(result), result.objective)).encode())
        peaks.append([key, k, int(mask.sum())])
        for a in [*(v for name, v in result.items() if name != "objective"), mask, fitted]:
            arr = np.asarray(a)
            if arr.dtype.hasobject:
                raise TypeError("cannot compare object bytes")
            h.update(
                repr(
                    (
                        type(a),
                        str(getattr(a, "unit", None)),
                        arr.dtype.str,
                        a.shape,
                        a.strides,
                        a.flags.num,
                        type(a.base),
                    )
                ).encode()
            )
            h.update(arr.tobytes())
    return dict(sha256=h.hexdigest(), peaks=peaks)


def input_state(curves):
    h = hashlib.sha256()
    for key, curve in curves:
        h.update(repr((key, curve.shape, curve.dtype.str)).encode())
        h.update(curve.tobytes())
    return h.hexdigest()


def worker(file, tier, arm):
    import astropy
    from astropy.timeseries.periodograms.bls import methods

    with np.load(file, allow_pickle=False) as z:
        curves = [(int(k), z[k]) for k in z.files[: TIERS[tier]]]
    before = input_state(curves)
    original = methods.bls_impl
    assert len(curves) == TIERS[tier]
    native = None
    if arm in ("current", "previous"):
        import rastropy
        from rastropy import _native

        native = digest(_native.__file__)
        assert _native.build_info()["profile"] == "release"
    else:
        assert "rastropy" not in sys.modules
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        manager = nullcontext() if native is None else rastropy.accelerate_transit_search(workers=1)
        with manager:
            results = search(curves)
        elapsed = time.perf_counter_ns() - start
        used = time.process_time_ns() - cpu
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert before == input_state(curves) and methods.bls_impl is original
    if native is not None:
        assert manager.accepted == len(curves)
        assert manager.restored and manager.declined == 0 and manager.last_workers == 1
    return dict(
        input=before,
        output=state(results),
        warnings=[[w.category.__name__, str(w.message)] for w in recorded],
        native=native,
        calls=0 if native is None else manager.accepted,
        elapsed_ns=elapsed,
        cpu_ns=used,
        rss_kib=rss,
        versions=[sys.version.split()[0], astropy.__version__, np.__version__],
    )


def check_row(row, reference, tier, arm, native):
    if row["native"] != native.get(arm) or row["calls"] != (TIERS[tier] if arm in native else 0):
        raise ValueError("wrong implementation")
    if min(row[k] for k in ("elapsed_ns", "cpu_ns", "rss_kib")) <= 0:
        raise ValueError("missing measurement")
    for key in ("input", "output", "warnings", "versions"):
        if row[key] != reference[key]:
            raise ValueError(f"comparison failed for {key}")


def run(args):
    folder = args.output.resolve()
    folder.mkdir(parents=True)
    stars = prepare(args.catalog, folder)
    installs = {"previous": args.previous.resolve(), "current": args.current.resolve()}
    native = {
        arm: digest(next((path / "rastropy").glob("_native*.so"))) for arm, path in installs.items()
    }
    if len(set(native.values())) != 2:
        raise ValueError("the two native versions must differ")
    (cpu,) = os.sched_getaffinity(0)
    plan = dict(
        source=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        driver=digest(__file__),
        native=native,
        data=PINNED_REFERENCE["sha256"],
        stars=stars,
        cpu=cpu,
        tiers=args.tiers,
        seed=SEED,
    )
    (folder / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    for tier in args.tiers:
        reference = None
        with (folder / f"{tier}.jsonl").open("x") as log:
            for index, arm in schedule(tier):
                path = [str(installs[arm]), str(ROOT)] if arm in installs else [str(ROOT)]
                env = dict(
                    os.environ,
                    PYTHONPATH=os.pathsep.join(path),
                    PYTHONHASHSEED="0",
                    **dict.fromkeys(THREADS, "1"),
                )
                raw = subprocess.check_output(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "benchmarks.transit_survey",
                        "worker",
                        str(folder / "stars.npz"),
                        tier,
                        arm,
                    ],
                    env=env,
                    cwd=ROOT,
                    text=True,
                )
                row = json.loads(raw)
                if reference is None:
                    reference = row
                check_row(row, reference, tier, arm, native)
                log.write(json.dumps(dict(index=index, arm=arm, **row)) + "\n")
                log.flush()
                print(tier, index, arm, round(row["elapsed_ns"] / 1e9, 5), flush=True)
    assert digest(__file__) == plan["driver"] and digest(args.catalog) == plan["data"]


def main():
    if not __debug__ or sys.flags.optimize:
        raise RuntimeError("run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    a = sub.add_parser("worker")
    a.add_argument("file", type=Path)
    a.add_argument("tier", choices=TIERS)
    a.add_argument("arm", choices=ARMS)
    a = sub.add_parser("run")
    for arg in ("catalog", "previous", "current", "output"):
        a.add_argument("--" + arg, type=Path, required=True)
    a.add_argument("--tiers", nargs="+", choices=TIERS, default=list(TIERS))
    args = parser.parse_args()
    if args.action == "worker":
        print(json.dumps(worker(args.file, args.tier, args.arm), allow_nan=False))
    else:
        run(args)


if __name__ == "__main__":
    main()
