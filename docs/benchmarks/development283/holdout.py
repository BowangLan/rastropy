"""Independent timing of short-duration BLS on four disjoint ZTF parts."""

import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from run import ARMS, ENGINES, checkpoint, identity

from benchmarks.transit_survey import input_state, state
from docs.benchmarks.development275.schedule import ROOT, SEED, orders, require, sha
from examples.short_transits import grid, read_curves, search

HERE = Path(__file__).resolve().parent
TIERS = dict(medium=4, large=16, super=64)


def sources():
    paths = [
        HERE / name
        for name in ("targets.json", "measure.sh", "holdout.sh", "candidates.py", "holdout.py")
    ]
    paths += [ROOT / name for name in ("benchmarks/index_lookup.py", "examples/short_transits.py")]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def counts(lengths):
    periods, durations = grid()
    days = durations.to_value("day")
    step = days.min() / 10
    wrap = np.ceil(periods.value / step).astype("i8")
    widths = np.floor(days / step + 0.5).astype("i8")
    return dict(
        observations=sum(lengths),
        trials=len(periods) * len(lengths),
        sample_period_pairs=len(periods) * sum(lengths),
        reference_windows=int((wrap[:, None] + 11 - widths).sum()) * len(lengths),
        mapped=sum(int(((wrap <= 32768) & (wrap >= 8 * n)).sum()) for n in lengths),
        sorted=sum(int(((wrap > 32768) & (wrap >= 32 * n)).sum()) for n in lengths),
    )


def sample(file, size, arm):
    import astropy
    from astropy.timeseries.periodograms.bls import methods

    curves = read_curves(file, size)
    require(len(curves) == size, "target count")
    before = input_state(curves)
    original = methods.bls_impl
    native = None
    if arm in ENGINES:
        import rastropy
        from rastropy import _native

        native = sha(Path(_native.__file__))
        require(_native.build_info()["profile"] == "release", "optimized build")
    else:
        require("rastropy" not in sys.modules, "contaminated control")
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
    require(methods.bls_impl is original and before == input_state(curves), "state changed")
    if native:
        require(manager.accepted == size and manager.declined == 0, "fallback")
        require(manager.last_workers == 1 and manager.restored, "scope")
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


def validate(row, first, arm, count, native):
    require(row["native"] == native.get(arm), "wrong module")
    require(row["calls"] == (count if arm in ENGINES else 0), "wrong call count")
    for field in ("input", "output", "warnings", "versions"):
        require(row[field] == first[field], f"different {field}")
    for field in ("cpu_ns", "elapsed_ns", "rss_kib"):
        require(type(row[field]) is int and row[field] > 0, field)


def measure(out):
    path = out / "records/holdout.json"
    path.parent.mkdir(exist_ok=True)
    require(not path.exists(), "use a fresh directory")
    manifest = json.loads((HERE / "targets.json").read_bytes())
    require(manifest == json.loads((out / "selected.json").read_bytes()), "catalog changed")
    file = out / "selected.npz"
    curves = read_curves(file)
    for (key, curve), (gaia, _, _, count, digest) in zip(curves, manifest["targets"], strict=True):
        require(key == gaia and curve.shape == (3, count), "curve identity")
        require(hashlib.sha256(curve.tobytes()).hexdigest() == digest, "curve bytes")
    record = dict(**identity(out), extra=sources(), seed=SEED, series={}, counts={})
    for tier, size in TIERS.items():
        record["counts"][tier] = counts([row.shape[1] for _, row in curves[:size]])
        rows = record["series"][tier] = []
        for i, order in enumerate([list(ARMS), *orders(ARMS, 2)]):
            for arm in order:
                env = os.environ.copy()
                if arm in ENGINES:
                    env["PYTHONPATH"] = f"{out / arm}:" + env["PYTHONPATH"]
                cmd = [sys.executable, "-B", __file__, str(file), str(size), arm]
                row = json.loads(subprocess.check_output(cmd, env=env))
                require(row["input"] == input_state(curves[:size]), "input order")
                validate(row, rows[0] if rows else row, arm, size, record["native"])
                rows.append(dict(**row, index=i, arm=arm))
                print(tier, i, arm, row["elapsed_ns"] / 1e9, flush=True)
                checkpoint(path, record)
    require(identity(out).items() <= record.items() and sources() == record["extra"], "identity")
    checkpoint(path, dict(**record, complete=True))


if __name__ == "__main__":
    if len(sys.argv) == 2:
        measure(Path(sys.argv[1]))
    else:
        _, file, size, arm = sys.argv
        print(json.dumps(sample(Path(file), int(size), arm), allow_nan=False))
