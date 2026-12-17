"""Recompute the untimed reference records on local archive data."""

import argparse
import json
import tempfile
from pathlib import Path

from archive import digest
from qualify import collect, require, stamp
from run import HERE, bindings, inputs, trial
from verify import SIZES, load, prior_product


def references(kepler, folder):
    local = {}
    with tempfile.TemporaryDirectory() as tmp:
        for tier in SIZES:
            files = inputs(kepler, folder, tier)
            observed = {}
            for key, paths in files.items():
                result = collect(paths)
                observed[key] = dict(cells=result["cells"], digest=stamp(result))
                if key == "hess":
                    sample = trial(key, paths, Path(tmp) / "audit.ecsv", "A", bindings(), True)
                    observed[key]["output"] = sample["output"]
            local[tier] = dict(
                inputs={p.name: digest(p) for seq in files.values() for p in seq},
                observed=observed,
            )
    return local


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kepler", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--repeat-kepler-fits",
        action="store_true",
        help="also repeat all three quadratic stock fits",
    )
    args = parser.parse_args()
    local = references(args.kepler, args.folder)
    require(local == load(HERE / "manifest.json")["local"], "changed reference")
    if args.repeat_kepler_fits:
        with tempfile.TemporaryDirectory() as tmp:
            for tier in SIZES:
                paths = inputs(args.kepler, args.folder, tier)["kepler"]
                sample = trial("kepler", paths, Path(tmp) / "stock.ecsv", "A", bindings(), True)
                # The live arrays report shape and strides as tuples. Encode
                # them exactly as run.py does when it archives an operation.
                recorded = json.loads(json.dumps(sample["output"], allow_nan=False))
                require(recorded == prior_product(tier), f"changed Kepler solution at {tier}")
    print(json.dumps({k: v["observed"] for k, v in local.items()}, sort_keys=True))


if __name__ == "__main__":
    main()
