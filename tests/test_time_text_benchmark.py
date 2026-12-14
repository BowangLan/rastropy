"""The time string benchmark must reject drift even in non-primary stages."""

import copy
import json

import numpy as np
import pytest
from astropy.time import Time

from benchmarks import time_text as bench


def journal():
    records = []
    n = bench.SIZES["wise"][1]
    assert bench.SIZES["fermi"][1] == n
    source = Time(np.full(n, 60000.0), format="mjd", precision=6)
    parsed = Time(np.full(n, "2023-02-25T00:00:00.000000"), format="isot")
    direct = bench.clock_state(parsed)
    iso = parsed.iso
    output = dict(
        text=bench.array(np.full(n, "2023-02-25T00:00:00.000000Z")),
        iso=bench.array(iso),
        source=bench.clock_state(source),
        parsed=bench.clock_state(parsed),
        direct=direct,
        unique_text=1,
    )
    for job in bench.jobs(bench.FILES, ["medium"]):
        case, _, turn, role = job
        native = role == "C"
        # Gates are deliberately much slower. They must have no effect on the estimate.
        tick = (500 if turn < 0 else 1) * (1 if native else 120)
        records.append(
            dict(
                job=job,
                runner=bench.runner(),
                input=bench.DATA[bench.FILES[case]][0],
                rows=n,
                python=["f" * 64] * 3 if native else None,
                native="a" * 64 if native else None,
                identity=["3.12.16", "7.2.4", "2.5.5", "2.0.1.5", "23.0.0", "x86_64", 1],
                routes=bench.routes(case) if native and turn < 0 else [],
                ns=dict(zip(bench.STAGES, [k * tick for k in (5, 1, 1, 1, 1, 2, 1)], strict=True)),
                cpu_ns=tick,
                peak_kib=20,
                both_peak_kib=21,
                output=output,
            )
        )
    return records


@pytest.fixture(scope="module")
def data():
    return json.loads(json.dumps(journal()))


def test_balance_complete_pairing_and_scope(data):
    rows = bench.summarize(data, ["medium"])
    assert len(rows) == 14
    for row in rows:
        assert row["ratio_ci"] == [120, 120]
        assert row["control_ci"] == [1, 1]
        assert row["qualifies"] is (row["stage"] == "file_to_iso")
    shifted = copy.deepcopy(data)
    for row in shifted:
        if row["job"][3] == "B":
            row["ns"]["file_to_iso"] *= 2
    assert not any(x["qualifies"] for x in bench.summarize(shifted, ["medium"]))
    bench.validate(data[:-1], ["medium"], complete=False)
    with pytest.raises(ValueError, match="incomplete"):
        bench.validate(data[:-1], ["medium"])
    with pytest.raises(ValueError, match="order"):
        bench.validate(list(reversed(data)), ["medium"])


@pytest.mark.parametrize(
    "field",
    [
        "rows",
        "input",
        "runner",
        "binary",
        "source",
        "identity",
        "stock",
        "gate",
        "timed",
        "metadata",
        "cache",
        "strides",
        "bytes",
        "peak",
        "stage",
        "cpu",
        "sum",
        "count",
    ],
)
def test_corrupt_worker(data, field):
    trial = copy.deepcopy(data)
    row = trial[-1]
    match field:
        case "rows":
            row["rows"] -= 1
        case "input":
            row["input"] = "2" * 64
        case "runner":
            row["runner"][1] = "3" * 64
        case "binary":
            row["native"] = "4" * 64
        case "source":
            row["python"][0] = "5" * 64
        case "identity":
            row["identity"][-1] += 1
        case "stock":
            trial[0]["native"] = "6" * 64
        case "gate":
            trial[1]["routes"].pop()
        case "timed":
            row["routes"] = bench.routes("fermi")
        case "metadata":
            row["output"]["direct"]["state"][2] += 1
        case "cache":
            row["output"]["parsed"]["cache"].clear()
        case "strides":
            row["output"]["text"][3][0] += 1
        case "bytes":
            row["output"]["source"]["jd"][1][0] = "7" * 64
        case "peak":
            row["both_peak_kib"] = 1
        case "stage":
            row["ns"]["direct_z"] = -1
        case "cpu":
            row["cpu_ns"] = 0
        case "sum":
            row["ns"]["parse_to_iso"] += 1
        case "count":
            row["output"]["unique_text"] = 0
    with pytest.raises(ValueError):
        bench.summarize(trial, ["medium"])
