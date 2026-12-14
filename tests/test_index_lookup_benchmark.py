"""Reject invalid measurements even if the reported median is favorable."""

import numpy as np
import pytest
from astropy.table import Table

from benchmarks import index_lookup as bench


def records():
    h = "a" * 64
    result = []
    for job in bench.jobs(["visits"], ["smoke"]):
        case, tier, turn, role = job
        candidate = role == "C"
        ns = 1_000 if candidate else 120_000
        result.append(
            dict(
                job=job,
                identity=["3.12", "7.2.4", "2.5.5", "23.0.0", "x86_64", 1],
                runner=bench.runner_id(),
                native=h if candidate else None,
                package=[h] * 4 if candidate else None,
                input=[bench.FILES[558][1]],
                rows=6183,
                requests=64,
                matches=1009,
                output=dict(request=h, labels=h, state=h),
                routes=[["table.index_lookup", "rust", "1", 1]] if candidate and turn == -1 else [],
                ns=dict(lookup=ns, selection=ns + 1000, file_to_table=ns + 4000, numpy_lookup=321),
                cpu_ns=ns + 4000,
                peak_kib=10,
            )
        )
    return result


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "role",
        "schedule",
        "data",
        "count",
        "request",
        "matches",
        "package",
        "binary",
        "stock",
        "resident",
        "control",
        "rss",
        "cpu",
        "dispatch",
        "cascade",
        "state",
        "labels",
        "query",
        "runner",
        "machine",
    ],
)
def test_invalid_evidence(mutation):
    log = records()
    a = log[0]
    c = log[1]
    match mutation:
        case "missing":
            log.pop()
        case "role":
            a["job"][3] = "C"
        case "schedule":
            log[2], log[3] = log[3], log[2]
        case "data":
            a["input"][0] = "1" * 64
        case "count":
            a["rows"] += 1
        case "request":
            a["requests"] -= 1
        case "matches":
            a["matches"] -= 1
        case "package":
            c["package"][2] = "b" * 64
        case "binary":
            c["native"] = "2" * 64
        case "stock":
            a["native"] = c["native"]
        case "resident":
            c["ns"]["selection"] = c["ns"]["lookup"] - 1
        case "control":
            del a["ns"]["numpy_lookup"]
        case "rss":
            a["peak_kib"] = -1
        case "cpu":
            a["cpu_ns"] = True
        case "dispatch":
            c["routes"].clear()
        case "cascade":
            log[4]["routes"] = c["routes"]
        case "state" | "labels":
            log[9]["output"][mutation] = "f" * 64
        case "query":
            a["output"]["request"] = "d" * 64
        case "runner":
            a["runner"] = "e" * 64
        case "machine":
            log[-1]["identity"][-1] += 1
    with pytest.raises(ValueError):
        bench.validate(log, ["visits"], ["smoke"])


def test_full_control_interval_required():
    log = records()

    def lookup():
        return bench.summarize(log, ["visits"], ["smoke"])[0]

    assert lookup()["qualifies"]
    stock_b = [r for r in log if r["job"][3] == "B"]
    for r in stock_b[:2]:
        r["ns"]["lookup"] = 100
    assert lookup()["ratio"] == 120
    assert not lookup()["qualifies"]


def test_numpy_alternative_checks_all_matches():
    t = Table(dict(id=[8, 3, 3, 3, 7, 3, 9, 8]))
    t.add_index("id")
    q = np.array([7, 3, 8, 7, 8])
    e = t.indices[0].index.data
    assert t.loc_indices[q] == bench.vector_search(e, q)
    with pytest.raises(ValueError, match="unknown ID"):
        bench.vector_search(e, np.array([7, 0]))
