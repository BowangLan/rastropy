"""Regenerate the recorded chronological and shuffled results with stock Astropy."""

import argparse
import json
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.stats import bayesian_blocks
from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check, convert, photometry, signals
from docs.benchmarks.infrared_survey.archive import HERE
from examples import infrared_search as app


def observations(folder, table=None):
    src = folder / "measurements.fits"
    convert.build(src, *convert.source(HERE))
    parents, rows = app.read(src)
    visits, selection = app.prepare(parents, rows)
    if table is not None:
        # A controlled replay can pin the input of the science calculation
        # to the original NumPy power results on another machine.
        visits = photometry.reconstruct(visits, selection, rows, table)
    expected = check.input_record(src, parents, rows, visits, selection)
    return visits, expected


def solve(visits, csv):
    before = check.arrays(*visits)
    fitted = app.fit(visits, bayesian_blocks)
    choices, states = app.detect(visits, fitted)
    app.save(csv, choices)
    outcome = check.partitions(visits, fitted, states, choices)
    require(before == outcome["samples"], "input mutation")
    outcome["file"] = check.check_file(csv, choices)
    require(check.arrays(*visits) == before, "CSV mutation")
    return outcome, choices, fitted, states


def replay(folder, n, *, verbose=False, table=None):
    require(0 <= n <= signals.TRIALS, "number of controls")
    visits, inputs = observations(folder, table)
    observed, choices, _, _ = solve(visits, folder / "observed.csv")
    controls, fitted = [], []
    for i in range(1, n + 1):
        shuffled = signals.shuffle(visits, i)
        result, selection, _, _ = solve(shuffled, folder / f"shuffle{i}.csv")
        require(result["fits"] == observed["fits"], "number of fits")
        controls.append(result)
        fitted.append(selection)
        if verbose and i % 10 == 0:
            print("Replayed", i, "controls", flush=True)
    # Labels are read for scoring only now. No dates from the catalog
    # were written to the input file that fit and detect used.
    labels = convert.labels(HERE)
    scores = signals.scores(choices, fitted, labels) if n else None
    return dict(
        inputs=inputs,
        observed=observed,
        choices=choices,
        shuffled=controls,
        scores=scores,
        draws=n,
    )


def check_replay(doc, record):
    n = record["draws"]
    require(len(record["shuffled"]) == n <= len(doc["shuffled"]), "draws")
    for key in ("inputs", "choices", "observed"):
        require(canonical(doc[key]) == canonical(record[key]), key)
    for j, trial in enumerate(record["shuffled"]):
        row = doc["shuffled"][j]
        require(row["index"] == j + 1 and row["outcome"] == trial, "permutation")
    if n == len(doc["shuffled"]):
        require(canonical(doc["scores"]) == canonical(record["scores"]), "held-out scores")
    return n


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="write a new independent replay record")
    cli.add_argument("--reference", type=Path, help="optional hosted report to compare")
    cli.add_argument("--power-table", type=Path, help="use saved fluxes from the diagnostic")
    args = cli.parse_args()
    data.conf.allow_internet = False
    require("rastropy" not in sys.modules, "Rastropy imported")
    table = None
    if args.power_table:
        require(
            args.reference and digest(args.reference.read_bytes()) == photometry.OBSERVED,
            "use the frozen full.json as --reference with --power-table",
        )
        table = photometry.measured_table(
            json.loads(args.power_table.read_bytes()), json.loads(args.reference.read_bytes())
        )
    with TemporaryDirectory() as temp, warnings.catch_warnings():
        warnings.simplefilter("error")
        result = replay(Path(temp), signals.TRIALS, verbose=True, table=table)
        require("rastropy" not in sys.modules, "Rastropy imported during replay")
    raw = canonical(result) + b"\n"
    with args.output.open("xb") as dest:
        dest.write(raw)
    print("Replay SHA-256", digest(raw))
    if args.reference:
        check_replay(json.loads(args.reference.read_bytes()), result)
        print("Matched chronological results, all permutations and held-out scores")
