"""Compare a fresh candidate with the archived stock observations, without timing it."""

import argparse
import hashlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
from report import GUIDE, IMAGE, MATRIX, require

import rastropy as r
from benchmarks.workloads import build


def array_hash(array):
    buf = io.BytesIO()
    np.save(buf, array, allow_pickle=False)
    return hashlib.sha256(buf.getbuffer()).hexdigest()


def replay(case, tier, expected, options):
    params = {}
    if case == GUIDE:
        params["photutils_guide"] = options.guide
    if case == IMAGE:
        params["sdss_dr7"] = options.catalog
    task = build(case, tier, **params)
    with warnings.catch_warnings(record=True) as seen, r.capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        output = task.candidate()
    require(not seen, [str(w.message) for w in seen])
    require(sum(dispatch.values()) == (2 if case == GUIDE else 1), dispatch)
    require(all(key[1] == "rust" for key in dispatch), dispatch)
    items = output if case == GUIDE else dict(image=output)
    require(set(items) == set(expected), case)
    for name, value in items.items():
        require(array_hash(value) == expected[name], (case, tier, name))
    print(f"{case} {tier} matched {len(items)} stock observations")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--guide", required=True, type=Path)
    parser.add_argument("--original-outputs", type=Path)
    args = parser.parse_args()
    if args.original_outputs:
        for case, tier in MATRIX:
            path = args.original_outputs / case / tier / "primary" / "manifest.json"
            output = json.loads(path.read_bytes())["outputs"]["astropy"]
            items = output["items"] if case == GUIDE else dict(image=output)
            replay(case, tier, {k: v["blob"] for k, v in items.items()}, args)
    else:
        data = json.loads(Path(__file__).with_name("measurements.json").read_bytes())
        require([(row["case"], row["tier"]) for row in data["records"]] == MATRIX, "matrix")
        for row in data["records"]:
            replay(row["case"], row["tier"], row["comparison"]["arrays"]["astropy"], args)


if __name__ == "__main__":
    main()
