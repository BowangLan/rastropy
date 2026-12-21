"""Position, order, parity and accounting invariants of the AVX-512 experiment."""

import itertools
import json
from collections import Counter

import numpy as np
import pytest

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.bls_wide import bounds, study, worker
from docs.benchmarks.development275.schedule import ENV, ROOT, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.mark.parametrize("key,span", list(itertools.product(BANDS, [4.0, 6.125, 9.75, 365.0])))
def test_sampled_positions_match_actual_keller_grid(key, span):
    p, d, i = study.sampled(key, span)
    full, expected, _ = grid(key, span)
    assert len(p) == len(i) == 8192 and np.all(np.diff(i) > 0)
    assert i[0] == 0 and i[-1] == len(full) - 1
    assert p.tobytes() == full[i].tobytes() and d.tobytes() == expected.tobytes()
    for pos, index in enumerate(i):
        assert index == (pos * (len(full) - 1)) // 8191


@pytest.mark.parametrize("n", [0, 1, 8193])
def test_out_of_domain_sample_sizes(n):
    with pytest.raises(ValueError, match="stratified sample"):
        study.sampled("long", 365, n)
    with pytest.raises(ValueError, match="stratified sample"):
        study.sampled("short", 0.1, 8192)


def test_group_sampling_and_exact_margins():
    bounds.check()
    assert len(study.TARGETS) == 33 and len(study.SETTINGS) == 4
    assert study.sequence(True) == [[-1, "stock"], [-1, "avx2"], [-1, "wide"]]
    plan = study.sequence(False)
    assert plan[:3] == study.sequence(True)
    rounds = [[k for m, k in plan if m == i] for i in range(9)]
    assert rounds[0] == list(study.ARMS)
    for rows in (rounds[1:5], rounds[5:9]):
        assert all(Counter(r) == Counter(study.ARMS) for r in rows)
        assert all(Counter(r) == Counter(study.ARMS) for r in zip(*rows, strict=True))
        assert Counter(k for row in rows for k in itertools.pairwise(row)) == Counter(
            itertools.permutations(study.ARMS, 2)
        )


def test_specialization_count_uses_per_period_occupancy_and_weight_domain():
    n = 100
    t = np.arange(n, dtype=float)
    s = np.ones(n) * 0.01
    y = t / 100
    p = np.array([0.004, 0.0399, 0.04, 0.04, 0.1])
    d = np.array([0.0005, 0.0009, 0.0013, 0.0018])
    assert study.dense_count(t, y, s, p, d, True) == 2
    s[-1] = 1e5
    assert study.dense_count(t, y, s, p, d, True) == 0
    assert study.dense_count(t, y, s, p, d, False) == 2
    assert study.dense_count(t, np.ones(n), s, p, d, False) == 0
    with pytest.raises(ValueError, match="one native chunk"):
        study.dense_count(t, y, s, p, d[:3], False)


@pytest.fixture(scope="module")
def small():
    designs = list(study.inputs(True))
    return {key: [worker.search(row, key, None, None) for row in designs] for key in study.SETTINGS}


def test_small_reference_matrix_and_reversible_scopes(small):
    import rastropy
    from rastropy import _native
    from rastropy._timeseries_checks import bls_issue, runtime_issue

    if runtime_issue() or bls_issue(_native, worker._impl):
        pytest.skip("BLS dispatch requires a verified installation")
    designs = list(study.inputs(True))
    actual = {
        key: [worker.search(row, key, rastropy, None) for row in designs] for key in study.SETTINGS
    }
    assert canonical(actual) == canonical(small)
    assert study.validate(actual, True) == 4112


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "band",
        "weights",
        "objective",
        "input",
        "ids",
        "size",
        "winner",
        "original_index",
        "inside",
        "state",
        "dense",
        "hashes",
    ],
)
def test_reject_altered_search(small, field):
    altered = json.loads(canonical(small))
    row = altered["weighted_snr"][-1]
    old = row[field]
    if type(old) is bool:
        row[field] = not old
    elif type(old) is int:
        row[field] = 999999
    elif field == "hashes":
        old["power"] = "a" * 64
    else:
        row[field] = "invalid"
    with pytest.raises(ValueError):
        study.validate(altered, True)


def simulated():
    host = dict(
        environment=ENV,
        cpus=[0],
        python="3.12.16",
        platform="Linux-x86_64",
        model="model",
        schedule=sha(ROOT / "docs/benchmarks/development275/schedule.py"),
    )
    header = dict(
        host=host,
        practice=False,
        plan=study.sequence(False),
        hardware=dict(models=["model"], flags=sorted(study.FEATURES), eligible=True, cpus=1),
        binaries={
            n: dict(wheel=f * 64, native=k * 64)
            for n, f, k in [("wide", "a", "b"), ("avx2", "c", "d")]
        },
    )
    build = dict(
        profile="release",
        target="x86_64-unknown-linux-gnu",
        opt_level="3",
        kernel_threads=1,
        debug_assertions=False,
        fast_math=False,
    )
    visit = dict(
        pid=73,
        arm="wide",
        round=-1,
        host=host,
        stack=study.scores.STACK,
        warnings=[],
        build=build,
        kib=15,
        calls=264,
        native="b" * 64,
        wide=2156728,
        timings={},
        outcome=digest(b"check"),
    )
    return header, visit


@pytest.mark.parametrize(
    "field",
    [
        "calls",
        "outcome",
        "native",
        "stack",
        "pid",
        "wide",
        "arm",
        "round",
        "warnings",
        "timings",
        "kib",
    ],
)
def test_every_candidate_needs_actual_wide_dispatch_and_stable_state(field):
    header, visit = simulated()
    study.check_head(header)

    def check():
        study.check_visit(header, visit, 2, set(), digest(b"check"), 2156728)

    check()
    visit[field] = {"cpu": 3} if field == "timings" else 0
    with pytest.raises(ValueError):
        check()


def test_ineligible_hardware_cannot_claim_performance():
    h, _ = simulated()
    h["hardware"].update(flags=["avx2", "fma"], eligible=False)
    with pytest.raises(ValueError, match="eligible CPU"):
        study.check_head(h)
    h.update(practice=True, plan=study.sequence(True))
    study.check_head(h)
