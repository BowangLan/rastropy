"""Independently search every distinct Fermi coordinate with inequality pruning."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from astropy.stats import Events

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from benchmarks.photon_blocks import DATA, FERMI, load, require, sha  # noqa: E402


def search(binary, values):
    # Obtain counts directly from the file values. Do not consult the library's
    # fit or solution for the search, including its permitted cut positions.
    times, multiplicities = np.unique(values.astype(np.float64), return_counts=True)
    edges = np.r_[times[0], (times[1:] + times[:-1]) / 2, times[-1]]
    penalty = Events().compute_ncp_prior(len(times))
    data = np.empty(1 + 2 * len(edges), dtype="<f8")
    data[0] = penalty
    data[1::2] = times[-1] - edges
    data[2::2] = np.r_[0, multiplicities.cumsum()]
    result = json.loads(subprocess.check_output([str(binary.resolve())], input=data.tobytes()))
    steps = result["transitions"]
    cut = np.asarray(result["indices"])
    require(0 < steps <= times.size * (times.size + 1) // 2, "transitions")
    require(cut[0] == 0 and cut[-1] == len(times) and np.all(np.diff(cut) > 0), "traceback")
    return {
        "events": len(values),
        "unique": len(times),
        "blocks": len(cut) - 1,
        "transitions": steps,
        "edges_sha256": hashlib.sha256(edges[cut].tobytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("case", choices=["arrival", "spectrum"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--journal", type=Path, default=HERE / "raw/photons.jsonl")
    parser.add_argument("--scale", type=Path, default=HERE / "scale.json")
    args = parser.parse_args()
    path = args.data / FERMI
    require(sha(path) == DATA[FERMI][0], "FITS hash")
    require("rastropy" not in sys.modules, "unexpected library")
    records = list(map(json.loads, args.journal.read_text().splitlines()))
    known = {
        x["rows"]: dict(
            unique=x["output"]["unique"],
            blocks=x["output"]["blocks"],
            edges_sha256=x["output"]["edges"][-1],
        )
        for x in records
        if x["job"][0] == args.case and x["job"][2:] == [-1, "A"]
    }
    require(sorted(known) == [2048, 8192, 32768], "stock sizes")
    results = []
    for n in [2048, 8192, 32768, 1048576, 2000000]:
        values, _ = load(path, args.case, n)
        found = search(args.binary, values)
        if n in known:
            expected = known[n]
            comparison = "astropy"
        else:
            [expected] = [
                x
                for x in json.loads(args.scale.read_text())
                if x["events"] == n and x["case"] == args.case
            ]
            require(
                hashlib.sha256(values.tobytes()).hexdigest() == expected["input_sha256"], "input"
            )
            comparison = "rastropy"
        for key in ("blocks", "unique", "edges_sha256"):
            require(found[key] == expected[key], f"{n} {key}")
        results.append(dict(case=args.case, compared_with=comparison, **found))
        print(args.case, n, comparison, "matched", found["transitions"], file=sys.stderr)
    require("rastropy" not in sys.modules, "unexpected library")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
