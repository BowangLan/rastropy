"""Verify control construction, label scoring and timing checks independently."""

from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest

import rastropy as rt
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check, convert, signals, study, worker
from examples import infrared_search as job
from rastropy.stats import bayesian_blocks as accelerated


def label(name=25):
    return dict(
        ParentSamp=str(name),
        RefTime="58000",
        startW1="57750",
        endW1="57900",
        startW2="58100",
        endW2="58400",
    )


@pytest.mark.parametrize(
    ("date", "matches"),
    [
        (57910.0, True),
        (58090.0, True),
        (58000.0, True),
        (np.nextafter(57910.0, 0.0), False),
        (np.nextafter(58090.0, 59000.0), False),
    ],
)
def test_inclusive_peak_tolerance_and_interval_overlap(date, matches):
    # The endpoints, not the date, determine the secondary metric.
    mean = float(date)
    for start, end, overlap in [
        (57900.0, 58100.0, True),
        (57901.0, 58100.0, False),
        (57900.0, 58099.0, False),
    ]:
        peak = job.Peak(start, end, mean, mean, 7.0)
        decision = signals.classification(job.Prediction(25, 9, False, peak), label())
        assert decision["matched"] is matches
        assert decision["overlap"] is overlap
        assert decision["both"] is (overlap and matches)
        assert decision["passing_candidate"] is False and decision["passing_match"] is False


def test_no_label_used_for_another_host():
    with pytest.raises(ValueError, match="wrong reference"):
        signals.classification(job.Prediction(24, 9, True, None), label())
    with pytest.raises(ValueError, match="minimum"):
        signals.classification(job.Prediction(25, 1, True, None), label())
    with pytest.raises(ValueError, match="peak dates"):
        signals.classification(
            job.Prediction(25, 7, True, job.Peak(0.0, 1.0, 2.0, 3.0, 1.0)), label()
        )


def test_keep_all_rows_and_score_gate_separately():
    records = [(i, n, n > 8, None) for i, n in enumerate((0, 1, 2, 8, 9, 15, 16, 17))]
    labels = [label(i) for i in range(8)]
    for i in (3, 6):
        records[i] = (*records[i][:3], [57800.0, 58200.0, 57850.0, 58150.0, 6.0])
    no_match = [(p, n, c, None) for p, n, c, _ in records]
    result = signals.scores(records, [no_match, records], labels)
    assert result["observed"] == dict(
        n=8,
        candidates=2,
        matched=2,
        overlap=2,
        both=2,
        passing=4,
        passing_candidate=1,
        passing_match=1,
    )
    assert [v["n"] for v in result["visits"].values()] == [2] * 4
    assert [v["matched"] for v in result["by_host"]] == [0, 0, 0, 1, 0, 0, 1, 0]
    assert [v["matched"] for v in result["trials"]] == [0, 2]


def test_keep_times_and_move_both_bands_with_errors():
    z = np.arange(30.0, dtype=float)
    v = job.Visits(
        np.array([34, 55, 98, 101]),
        np.array([0, 0, 1, 11, 30]),
        z * 180,
        np.stack([z + 1, z + 2]),
        np.stack([z + 3, z + 4]),
        np.ones(30, dtype=int) * 3,
    )
    before = check.arrays(*v)
    order = set()
    for rep in range(1, 101):
        w = signals.shuffle(v, rep)
        assert check.arrays(*w) == check.arrays(*signals.shuffle(v, rep))
        assert w.times is v.times and w.offsets is v.offsets
        assert w.flux[0, 0] == 1.0
        for a, b in [(1, 11), (11, 30)]:
            np.testing.assert_array_equal(np.sort(w.flux[0, a:b]), z[a:b] + 1)
        for k, series in enumerate([*w.flux, *w.errors]):
            np.testing.assert_array_equal(series, w.flux[0] + k)
        order.add(check.arrays(*w))
    assert len(order) == 100 and check.arrays(*v) == before
    with pytest.raises(ValueError, match="replicate"):
        signals.shuffle(v, 0)


def test_counterbalance_independent_of_warmup():
    first, *rows = study.schedule()
    methods = list(study.ARM)
    assert first == methods and len(rows) == 36
    assert rows == study.schedule()[1:]
    assert all(sorted(order) == sorted(methods) for order in rows)
    for column in zip(*rows, strict=True):
        assert Counter(column) == Counter(methods * 6)
    neighbors = Counter(p for row in rows for p in pairwise(row))
    assert neighbors == Counter({pair: 6 for pair in permutations(methods, 2)})


@pytest.mark.parametrize(
    "failure", ["timings", "rust", "digest", "kib", "order", "warmup", "missing"]
)
def test_disallow_corrupt_round(failure):
    result = dict(fits=18)
    keys = study.schedule()[2]
    row = dict(order=keys, index=2, warmup=False, values={})
    for arm, mode in study.ARM.items():
        row["values"][arm] = dict(
            timings={c: 3 if "_" not in c else 1 for c in study.TIMINGS},
            rust=0 if mode == "stock" else 18,
            kib=1000,
            digest=digest(canonical(result)),
        )
    high = dict.fromkeys(keys, 0)
    study.check_round(row, 2, keys, high, result)
    if failure in ("kib", "rust", "digest"):
        row["values"]["scope"][failure] = 0
    elif failure == "timings":
        row["values"]["stock"]["timings"]["prepare_cpu"] = 2
    elif failure == "order":
        row["order"] = keys[::-1]
    elif failure == "warmup":
        row["warmup"] = True
    else:
        del row["values"]["repeat"]
    with pytest.raises(ValueError):
        study.check_round(row, 2, keys, high, result)


def test_end_to_end_visit_all_routes_and_shuffled_inputs(tmp_path):
    rows = []
    for k in range(10):
        for j in range(4):
            y = 10.0 if 3 <= k < 6 else 12.0
            rows.append(
                (25, 55000.0 + k * 180 + j / 8, 0.1, 0, b"00", b"AA", 10, 1.0, y, 0.03, y, 0.04)
            )
    source = tmp_path / "exposures.fits"
    dest = tmp_path / "predictions.csv"
    convert.build(source, np.array([20, 25]), np.array(rows, dtype=job.FIELDS))
    initial = check.initial(source)
    assert initial["sizes"] == [40, 40, 40, 40, 40, 40, 10] and initial["fits"] == 2
    for replicate in (0, 1):
        result = None
        for api, blocks, scoped in (
            (None, job.bayesian_blocks, False),
            (rt, accelerated, False),
            (rt, job.bayesian_blocks, True),
        ):
            outcome, choices, meta = worker.visit(
                source, dest, initial, api, blocks, scoped, replicate
            )
            if result is None:
                result = outcome
            assert outcome == result
            assert meta["rust"] == (2 if api else 0)
            assert not dest.exists()
            if not replicate:
                assert choices[1].peak.date == 55540.1875
                assert outcome["samples"] == initial["visits"]
    assert initial == check.initial(source)
