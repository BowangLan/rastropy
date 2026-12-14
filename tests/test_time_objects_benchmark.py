"""The datetime benchmark must reject incomplete or non-equivalent measurements."""

import datetime as dt

import pytest

from benchmarks import time_objects as clock

CASES, TIERS = ["utc"], ["medium"]


def records():
    rows = []
    for job in clock.jobs(CASES, TIERS):
        _, _, turn, role = job
        routes = []
        if turn == -1 and role == "C":
            routes = [["time.datetime", "rust", "aware", 1], ["time.datetime_input", "rust", "", 1]]
        factor = 1 if role == "C" else 120
        rows.append(
            dict(
                job=job,
                runner=clock.sha(clock.HERE),
                input=clock.DATA[clock.WISE][0],
                native="d" * 64 if role == "C" else None,
                identity=["3.12.16", "7.2.4", "2.5.5", "2.0.1.5", "23.0.0", "x86_64", 1],
                rows=4096,
                routes=routes,
                peak_kib=1024,
                output=dict(
                    objects="a" * 64,
                    flags=1287,
                    format="datetime",
                    scale="utc",
                    jd=[["b" * 64, 1287, [8]] for _ in range(4)],
                ),
                ns=dict(zip(clock.STAGES, [x * factor for x in [100, 200, 100, 300]], strict=True)),
            )
        )
    return rows


def test_paired_rounds_and_noisy_control():
    data = records()
    rows = clock.summarize(data, CASES, TIERS)
    assert len(rows) == 4 and all(x["qualifies"] and x["ratio"] == 120 for x in rows)
    for r in data:
        if r["job"][-1] == "B":
            r["ns"] = {k: 2 * v for k, v in r["ns"].items()}
    assert not any(x["qualifies"] for x in clock.summarize(data, CASES, TIERS))


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.pop(),
        lambda r: r.reverse(),
        lambda r: r[1]["routes"].pop(),
        lambda r: r[3]["output"]["jd"][3].__setitem__(0, "c" * 64),
        lambda r: r[4]["output"].update(objects="b" * 64),
        lambda r: r[-1]["ns"].update(export=0),
        lambda r: r[-1]["ns"].update(roundtrip=1),
        lambda r: r[1].update(native="e" * 64),
        lambda r: r[0].update(native="d" * 64),
        lambda r: r[5].update(rows=512),
        lambda r: r[2].update(input="c" * 64),
        lambda r: r[3].update(runner="c" * 64),
        lambda r: r[4].update(identity=["other"]),
        lambda r: r[4].update(peak_kib=-1),
    ],
)
def test_tampering_or_incomplete_records(change):
    data = records()
    change(data)
    with pytest.raises(ValueError):
        clock.validate(data, CASES, TIERS)


def test_clock_signature_observes_fold_position_timezone_and_negative_days():
    t = dt.datetime(2016, 11, 6, 1, 30)
    assert t == t.replace(fold=1)
    assert clock.clock_digest([t], "naive") != clock.clock_digest([t.replace(fold=1)], "naive")
    with pytest.raises(ValueError, match="tz"):
        clock.clock_digest([t], "utc")
    d = dt.timedelta(microseconds=-1)
    assert clock.clock_digest([d, -d], "cadence") != clock.clock_digest([-d, d], "cadence")
