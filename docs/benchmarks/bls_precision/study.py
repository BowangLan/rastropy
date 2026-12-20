"""Project only the trial frequency to binary32. Retain every nominal trial."""

import re
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS as LIMITS
from benchmarks.keller_bls import grid
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.keller_sample import study as base
from docs.benchmarks.keller_sample import verify as original
from examples import keller_population as app

HERE = Path(__file__).resolve().parent
FOLDS = 5
CASES = tuple(range(len(base.TARGETS)))
FILES = (
    *base.FILES,
    "docs/benchmarks/period_checks.py",
    "docs/benchmarks/record_checks.py",
    "docs/benchmarks/keller_sample/verify.py",
    *(f"docs/benchmarks/keller_sample/target{i:02d}.json" for i in CASES),
    ".github/workflows/bls-precision.yml",
    *(
        f"docs/benchmarks/bls_precision/{file}"
        for file in ("METHOD.md", "study.py", "run.py", "measure.sh", "sources.txt")
    ),
)


def sources():
    paths = (HERE / "sources.txt").read_text().splitlines()
    require(paths == sorted(set(paths)), "source inventory")
    hashes = {name: sha(ROOT / name) for name in (*FILES, *paths)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def order(i):
    require(i in CASES, "target")
    return ["stock", "rust"] if i % 2 == 0 else ["rust", "stock"]


def projection(periods, df):
    """Use the same order and multiplicities, including ties induced by the cast."""
    f = np.reciprocal(periods)
    f32 = f.astype(np.float32)
    require(np.all(f[1:] > f[:-1]) and np.all(f32[1:] >= f32[:-1]), "grid ordering")
    duplicates = int(np.count_nonzero(f32[1:] == f32[:-1]))
    delta = np.abs(f - f32.astype(np.float64))
    info = dict(
        original=digest(periods),
        binary32=digest(f32),
        trials=len(f),
        duplicates=duplicates,
        max_steps=float(delta.max() / df),
    )
    return np.reciprocal(f32.astype(np.float64)), info


def projected_at(band, df, ids):
    """Independent reconstruction of selected trials via scalar frequency operations."""
    lo, hi, *_ = LIMITS[band]
    out = []
    for i in ids:
        nominal_period = 1.0 / min(1.0 / lo, 1.0 / hi + i * df)
        out.append(1.0 / float(np.float32(1.0 / nominal_period)))
    return np.array(out)


def check_peak(t, flux, band, b, full=False):
    """Refit every reported maximum with unchanged Astropy, including repeated periods."""
    model = BoxLeastSquares(t, flux)
    ties = b["ties"]
    df = b["df"]
    ids = [v["index"] for v in ties]
    trial = projected_at(band, df, ids)
    require(trial.tolist() == [v["days"] for v in ties], "frequency quantization")
    if full:
        raw, widths, step = grid(band, np.ptp(t))
        periods, info = projection(raw, step)
        require(step == df and info == b["projection"], "all grid entries")
        require(digest(periods) == b["sha256"]["period"], "rounded period vector")
        require(periods[ids].tobytes() == trial.tobytes(), "trial order")
        state = snapshot(model, t, flux, periods, widths)[0]
        require(b["state"] == digest(canonical(state)), "model and input state")
    else:
        _, widths, _ = grid(band, 0.0005)
    require(widths.tolist() == b["widths"], "fixed durations")
    r = model.power(trial, widths, method="fast", objective="likelihood", oversample=10)
    require(np.all(r.power == b["peak"]) and 0.0 < b["peak"] < np.inf, "maximum power")
    for j, v in enumerate(ties):
        mask = model.transit_mask(t, trial[j], r.duration[j], r.transit_time[j])
        require(digest(mask) == v["mask"], "membership")
        if j == 0:
            expected = app.candidate((r, j, mask)) | {"index": v["index"]}
            require(canonical(expected) == canonical(b["candidate"]), "first maximum")


def verify(doc, i, *, full=False, smoke=False):
    require(doc["complete"] is True and doc["index"] == i and doc["shard"] == i % FOLDS, "index")
    require(doc["order"] == order(i), "pair order")
    machine = doc["host"]
    require(machine["environment"] == ENV and len(machine["cpus"]) == 1, "single CPU")
    require(machine["python"] == "3.12.16" and "x86_64" in machine["platform"], "platform")
    require(machine["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "host")
    require(doc["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
    require(set(doc["binaries"]) == {"wheel", "native"}, "wheel")
    for group in (doc["binaries"], doc["stack"]["modules"]):
        require(all(re.fullmatch("[a-f0-9]{64}", k) for k in group.values()), "modules")
    build = doc["build"]
    require(build["profile"] == "release" and build["opt_level"] == "3", "build")
    require(not build["debug_assertions"] and not build["fast_math"], "optimization")
    require(build["kernel_threads"] == 1, "threads")
    payload = doc["science"]
    base.verify_science(payload, i, smoke)
    code = digest(canonical(payload))
    for arm, visit in zip(doc["order"], doc["visits"], strict=True):
        base.verify_visit(visit, arm, code)
    t, flux, _ = app.read(base.HERE / "epochs.csv", base.TARGETS[i])
    if smoke:
        t = t * (6.0 / t[-1])
    else:
        saved = original.read(i)["science"]
        require(saved["initial"] == payload["initial"], "different preselection")
    for key, b in payload["bands"].items():
        p = b["projection"]
        require(p["trials"] == b["sizes"][1] and 0 <= p["duplicates"] < p["trials"], "count")
        require(0 <= p["max_steps"] < 1.0 and b["true"] is None, "grid or labels")
        if not smoke:
            ref = saved["bands"][key]
            require(p["original"] == ref["sha256"]["period"], "changed original trial periods")
            for field in ("df", "sizes", "baseline_days", "widths", "input_sha256"):
                require(b[field] == ref[field], field)
        check_peak(t, flux, key, b, full)
