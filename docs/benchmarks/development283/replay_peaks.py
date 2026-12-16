"""Apply the archived stock floating-point differences on a baseline CPU dispatch."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from astropy.timeseries.periodograms.bls import methods

import rastropy
from benchmarks.transit_survey import input_state, state
from docs.benchmarks.development275.schedule import require, sha
from examples import short_transits as example
from rastropy import _native

HERE = Path(__file__).resolve().parent


def replay(curves, record, mode):
    periods, durations = example.grid()
    bls = example.BoxLeastSquares
    kernel = methods.bls_impl
    i = 0

    def adjust(key, values):
        require(values.dtype == np.dtype("f8") and np.all(values > 0), "positive binary64")
        bits = values.view("i8")
        for j, offset in record["deltas"].get(key, []):
            bits[j] += offset

    if mode in ("grid", "both"):
        adjust("periods", periods.value)

    def make(t, y, dy):
        nonlocal i
        if mode in ("photometry", "both"):
            adjust(f"flux{i}", y)
            adjust(f"error{i}", dy)
        i += 1
        return bls(t, y, dy=dy)

    expected = record["rows"][mode]
    require(input_state(curves) == expected["input"], "input")
    with (
        patch.object(example, "BoxLeastSquares", make),
        patch.object(example, "grid", return_value=(periods, durations)),
        rastropy.accelerate_transit_search(workers=1) as scope,
    ):
        results = example.search(curves)
    require(methods.bls_impl is kernel and scope.restored, "restoration")
    require(scope.accepted == i == 64 and scope.declined == 0, "dispatch")
    require(input_state(curves) == expected["input"], "changed input")
    obs = state(results)
    require(obs.items() <= expected.items(), f"stock result differs for {mode}")
    if mode in ("both", "limited"):
        for switch in record["switches"]:
            key, k, result, mask, _ = results[switch["index"]]
            row = switch["default" if mode == "both" else "limited"]
            require(key == switch["source"] and k == row["trial"], "peak index")
            require(float(result.period[k].value) == row["period"], "period")
            require(float(result.power[k]) == row["power"], "score")
            require(np.flatnonzero(mask).tolist() == row["mask"], "membership")
            tied = np.flatnonzero(result.power == result.power[k])
            require(len(tied) == row["ties"] and k == tied[0], "tie behavior")
    return dict(sha256=obs["sha256"], accepted=scope.accepted, restored=scope.restored)


if __name__ == "__main__":
    curves = example.read_curves(Path(sys.argv[1]))
    record = json.loads((HERE / "selection.json").read_bytes())["selection"]
    rows = {m: replay(curves, record, m) for m in ("limited", "grid", "photometry", "both")}
    print(
        json.dumps(
            dict(native=sha(Path(_native.__file__)), driver=sha(Path(__file__)), rows=rows),
            indent=2,
        )
    )
