"""A separate, balanced single-object follow-up to the ZTF batch measurements."""

import argparse
import json
import os
import random
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from benchmarks import transit_survey as survey

SEED = 20261220
ARMS = ("stock", "control", "current")


def schedule():
    """Shuffle objects, then rotate every arm through all three positions."""
    rng = random.Random(SEED)
    for index in rng.sample(range(32), 32):
        arms = rng.sample(ARMS, 3)
        for offset in rng.sample(range(3), 3):
            for arm in arms[offset:] + arms[:offset]:
                yield index, arm


def call(curve, arm):
    from astropy.timeseries.periodograms.bls import methods

    import rastropy

    original = methods.bls_impl
    before = survey.input_state(curve)
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        start = time.perf_counter_ns()
        manager = (
            rastropy.accelerate_transit_search(workers=1) if arm == "current" else nullcontext()
        )
        with manager:
            result = survey.search(curve)
        elapsed = time.perf_counter_ns() - start
    if arm == "current":
        assert manager.restored and manager.accepted == 1
        assert manager.last_workers == 1 and manager.declined == 0
    assert original is methods.bls_impl and before == survey.input_state(curve)
    return result[0], elapsed, [[w.category.__name__, str(w.message)] for w in log]


def run(root):
    import astropy

    from rastropy import _native

    plan = json.loads((root / "plan.json").read_bytes())
    native = survey.digest(_native.__file__)
    assert native == plan["native"]["current"] and _native.build_info()["profile"] == "release"
    assert all(os.environ[k] == "1" for k in survey.THREADS)
    assert os.sched_getaffinity(0) == {plan["cpu"]}
    with np.load(root / "stars.npz", allow_pickle=False) as data:
        curves = [(int(key), data[key]) for key in data.files]
    with (root / "super.jsonl").open() as f:
        ref = json.loads(next(f))
    assert ref["arm"] == "stock" and ref["index"] == 0
    assert ref["versions"][1:] == [astropy.__version__, np.__version__]
    assert survey.input_state(curves) == ref["input"]
    warm = []
    for arm in ARMS:
        result, _, messages = call([curves[0]], arm)
        warm.append([survey.state([result]), messages])
    assert warm[0] == warm[1] == warm[2]
    responses = {}
    combined = [None] * len(curves)
    rows = []
    for index, arm in schedule():
        result, elapsed, messages = call([curves[index]], arm)
        observed = [survey.state([result]), messages]
        key = curves[index][0]
        if key not in responses:
            responses[key] = observed
            combined[index] = result
            print("Star", len(responses), key, flush=True)
        assert observed == responses[key]
        rows.append([index, arm, elapsed])
    assert survey.state(combined) == ref["output"]
    return dict(
        seed=SEED,
        input=ref["input"],
        output=ref["output"]["sha256"],
        native=native,
        warmup=warm[0],
        observations=[responses[key] for key, _ in curves],
        samples=rows,
    )


def check(ok):
    if not ok:
        raise ValueError("inconsistent single-object measurements")


def summarize(series, batches):
    plan = batches["plan"]
    ref = batches["series"]["super"][0]
    check(series["seed"] == SEED and series["native"] == plan["native"]["current"])
    check(series["input"] == ref["input"] and series["output"] == ref["output"]["sha256"])
    check(len(series["observations"]) == len(plan["stars"]) == 32)
    check(series["warmup"] == series["observations"][0])
    warnings_ = []
    for i, (answer, messages) in enumerate(series["observations"]):
        check(answer["peaks"] == [ref["output"]["peaks"][i]] and len(answer["sha256"]) == 64)
        warnings_.extend(messages)
    check(warnings_ == ref["warnings"])
    check([(i, arm) for i, arm, ns in series["samples"]] == list(schedule()))
    grouped = [[[] for _ in ARMS] for _ in range(32)]
    for i, arm, ns in series["samples"]:
        check(type(ns) is int and ns > 0)
        grouped[i][ARMS.index(arm)].append(ns)
    times = np.median(np.asarray(grouped, dtype=float), axis=2)
    ratios = times[:, 0, None] / times[:, 1:]
    indices = np.random.default_rng(SEED).integers(0, 32, size=(10000, 32))
    ci = np.percentile(np.median(ratios[indices], axis=1), [2.5, 97.5], axis=0)
    stable = bool(0.95 <= ci[0, 0] and ci[1, 0] <= 1.05)
    return dict(
        stock_over_control=[float(np.median(ratios[:, 0])), *ci[:, 0].tolist()],
        stock_over_rust=[float(np.median(ratios[:, 1])), *ci[:, 1].tolist()],
        range=[float(ratios[:, 1].min()), float(ratios[:, 1].max())],
        stable=stable,
        faster=bool(stable and ci[0, 1] > 1 and np.median(ratios[:, 1]) > 1.05),
        at_least_100=int((ratios[:, 1] >= 100).sum()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions required")
    series = run(args.folder)
    with (args.folder / "individual.json").open("x") as stream:
        json.dump(series, stream, indent=1, allow_nan=False)
        stream.write("\n")
