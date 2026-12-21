"""Fit the predefined WISE exposure partitions. No labels, reference dates or timing."""

import argparse
import json
import lzma
import platform
import sys
import warnings
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import audit
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.wise_split import inputs
from examples import infrared_search as app
from examples import wise_followup


def encode(curve, fitted, choices, states, alerts):
    """Use original local visit numbers. Retain both high masks, peak dates and scores."""
    v, labels = curve
    out = []
    for i, (choice, state, alert, edges) in enumerate(
        zip(choices, states, alerts, fitted, strict=True)
    ):
        lo, hi = v.offsets[i : i + 2]
        ids = labels[lo:hi]
        absent = hi - lo < 2
        require(absent == (state is None) == (edges is None), "fit presence")
        expected = audit.expected(v.times[lo:hi], v.flux[:, lo:hi], v.errors[:, lo:hi], state)
        require(canonical(expected) == canonical(alert), "independent review")
        require(choice.peak is None or alert is None, "disjoint lists")
        masks = None if state is None else [ids[b.high].tolist() for b in state]
        single = None if alert is None else [int(ids[alert.visit]), alert.date, alert.score]
        out.append([choice.parent, choice.visits, choice.passes, choice.peak, single, masks])
    return out


def fit(name, curve, blocks, source_rows=None):
    before = check.arrays(*curve.data, curve.ids)
    v = curve.data
    fitted = app.fit(v, blocks)
    choices, states = app.detect(v, fitted)
    alerts = wise_followup.review(v, choices, states)
    metrics = check.partitions(v, fitted, states, choices)
    audit.original.check_predictions(v, fitted, choices, states)
    payload = encode(curve, fitted, choices, states, alerts)
    require(before == check.arrays(*curve.data, curve.ids), "unchanged inputs")
    return dict(
        name=name,
        records=payload,
        samples=before,
        members=None if source_rows is None else check.arrays(source_rows),
        results=metrics,
        review=digest(canonical(alerts)),
    )


def series(sample, rows):
    yield "full", sample.full, None, None
    yield "restricted", sample.restricted, None, None
    for key in inputs.SPLITS:
        for arm, curve, indices, err in inputs.groups(sample, key, rows):
            yield key + "-" + arm, curve, indices, err


def compare(folder, *, rust=False, scalar=False):
    """Both runs begin from the same saved magnitude conversion and new FITS reads."""
    folder.mkdir(exist_ok=False)
    require("rastropy" not in sys.modules, "start with a fresh interpreter")
    dataset, rows = inputs.load(scalar=scalar)
    blocks = app.bayesian_blocks
    binary = None
    if rust:
        import rastropy
        from rastropy import _native
        from rastropy.stats import bayesian_blocks

        blocks = bayesian_blocks
        binary = sha(Path(_native.__file__))
    info = dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        method=inputs.METHOD,
        power=inputs.POWER,
    )
    require(info["astropy"] == "7.2.4", "reference version")
    run = dict(info=info, binary=binary, scalar=scalar, stages=[])
    result = folder / "groups.jsonl"
    total = Counter()
    with result.open("xb") as fp:
        for key, curve, indices, err in series(dataset, rows):
            context = rastropy.capture_dispatch(details=True) if rust else nullcontext()
            with context as calls:
                record = fit(key, curve, blocks, indices)
            n = record["results"]["fits"]
            if rust:
                require(
                    calls == {("stats.bayesian_blocks", "rust", "measures"): n}, "complete dispatch"
                )
                total.update(calls)
            else:
                require("rastropy" not in sys.modules, "unmodified reference")
            payload = canonical(record) + b"\n"
            fp.write(payload)
            fp.flush()
            stage = dict(
                name=key,
                sha256=digest(payload),
                fits=n,
                edges=record["results"]["counts"][0],
                error=err,
            )
            run["stages"].append(stage)
            print(key, n, stage["edges"], stage["sha256"], flush=True)
    raw = result.read_bytes()
    compressed = lzma.compress(raw, preset=3)
    with (folder / "groups.jsonl.xz").open("xb") as out:
        out.write(compressed)
    run.update(sha256=digest(raw), compressed=digest(compressed), dispatch=list(total.items()))
    with (folder / "summary.json").open("xb") as out:
        out.write(canonical(run) + b"\n")
    print(json.dumps(dict(sha256=run["sha256"], dispatch=run["dispatch"])), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--rust", action="store_true")
    cli.add_argument(
        "--scalar", action="store_true", help="verify assignments and photometry independently"
    )
    data.conf.allow_internet = False
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        compare(**vars(cli.parse_args()))
