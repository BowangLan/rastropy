"""Hold visits and the solver fixed while varying the NumPy magnitude conversion.

These are untimed cross-machine checks using stock Astropy, after the benchmark.
"""

import argparse
import json
import platform
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import (
    check,
    convert,
    photometry,
    replay,
    signals,
)
from docs.benchmarks.infrared_survey.archive import HERE
from examples import infrared_search as app

POWER = "af4d08487d96cd2677eb689189f4e92d5abc9965da534d799498f5234dae67d9"
BASELINE = "69d142075e8644e5b3374ddda6bc0cc764ada1cb30e7ab3e53836f52907a73c4"
KERNELS = ("default", "restricted")


def load():
    docs = []
    for name, h in (("full", photometry.OBSERVED), ("power", POWER), ("baseline", BASELINE)):
        raw = (HERE / f"{name}.json").read_bytes()
        require(digest(raw) == h, name)
        docs.append(json.loads(raw))
    return docs


def normalized(choices, states):
    """Drop only numeric baseline summaries and peak scores."""
    runs = []
    for signal, pair in zip(choices, states, strict=True):
        above = None if pair is None else [g.high.tolist() for g in pair]
        event = None if signal.peak is None else signal.peak[:4]
        runs.append([signal.parent, signal.visits, signal.passes, event, above])
    return runs


def compare_draw(left, right):
    original, other = normalized(*left), normalized(*right)
    changed = [a[0] for a, b in zip(original, other, strict=True) if a != b]
    errors = []
    for a, b in zip(left[0], right[0], strict=True):
        if a.peak and b.peak:
            errors.append(abs(a.peak.score - b.peak.score) / a.peak.score)
    return dict(
        changed=changed,
        n=len(original),
        shared_candidates=len(errors),
        score_changes=sum(x > 0 for x in errors),
        max_relative=max(errors, default=0),
        masks_and_dates=[digest(canonical(q)) for q in (original, other)],
    )


def solve(folder):
    doc, report, baseline = load()
    source = folder / "observations.fits"
    convert.build(source, *convert.source(HERE))
    require(photometry.audit(report, source) == report["effects"], "photometry audit")
    parents, rows = app.read(source)
    visits, m = app.prepare(parents, rows)
    cases = []
    for key, truth in zip(KERNELS, (doc, baseline), strict=True):
        v = photometry.reconstruct(visits, m, rows, report[key])
        require(check.input_record(source, parents, rows, v, m) == truth["inputs"], "input arrays")
        cases.append(v)
    records = []
    for i in range(signals.TRIALS + 1):
        results = []
        for j, v in enumerate(cases):
            current = signals.shuffle(v, i) if i else v
            answer, choices, _, states = replay.solve(current, folder / f"predicted-{j}-{i}.csv")
            if i:
                expected = (doc["shuffled"][i - 1]["outcome"], baseline["shuffled"][i - 1])[j]
            else:
                expected = (doc, baseline)[j]["observed"]
            require(answer == expected, f"full decision {i}/{j}")
            results.append((choices, states))
        records.append(dict(index=i, **compare_draw(*results)))
        if i % 10 == 0:
            print("Verified both conversions at draw", i, flush=True)
    return dict(
        script=sha(Path(__file__)),
        replay=sha(HERE / "replay.py"),
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        measurements=photometry.OBSERVED,
        power=POWER,
        baseline=BASELINE,
        records=records,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    data.conf.allow_internet = False
    require("rastropy" not in sys.modules, "stock only")
    with warnings.catch_warnings(), TemporaryDirectory() as temp:
        warnings.simplefilter("error")
        result = solve(Path(temp))
    require("rastropy" not in sys.modules, "stock only")
    with args.output.open("xb") as out:
        out.write(canonical(result) + b"\n")
    print("Sensitivity checks SHA-256", sha(args.output))
