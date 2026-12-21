"""Same WISE decisions, including empty sources, cutoff equality and first tied alerts."""

import itertools
import math
from collections import Counter

import numpy as np
import pytest

from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import audit, search
from docs.benchmarks.infrared_survey import check, convert
from docs.benchmarks.wise_batch import study, worker
from examples import infrared_search as app
from examples import wise_batch as batch
from examples import wise_followup
from rastropy.stats import bayesian_blocks


def sample(sizes, seed=41):
    rng = np.random.default_rng(seed)
    n = sum(sizes)
    times = np.concatenate([np.arange(k) * 180.0 + 55100 for k in sizes] or [np.empty(0)])
    v = app.Visits(
        np.arange(len(sizes), dtype=np.int64) - 10,
        np.asarray([0, *itertools.accumulate(sizes)], dtype=np.int64),
        times,
        rng.uniform(0.03, 34, (2, n)),
        rng.uniform(0.01, 1.3, (2, n)),
        np.full(n, 5),
    )
    return v


def partition(v, seed=None):
    rng = np.random.default_rng(seed)

    def split(t):
        mid = (t[:-1] + t[1:]) / 2
        if seed is not None:
            mid = mid[rng.random(len(mid)) < 0.5]
        return np.r_[t[0], mid, t[-1]]

    return [
        tuple(split(v.times[a:b]) for _ in (0, 1)) if b - a >= 2 else None
        for a, b in itertools.pairwise(v.offsets)
    ]


def equal(v, edges):
    def snapshot():
        return check.arrays(*v, *(x for e in edges if e is not None for x in e))

    before = snapshot()
    choices, states = app.detect(v, edges)
    alerts = wise_followup.review(v, choices, states)
    out, actual, added = batch.review(v, edges)
    assert canonical((choices, alerts)) == canonical((out, added))
    assert all(type(x.passes) is bool for x in out)
    masks = []
    for expected, observed in zip(states, actual, strict=True):
        if expected is None:
            assert observed is None
            continue
        for x, y in zip(expected, observed, strict=True):
            assert np.array(x[:3], dtype=float).tobytes() == np.array(y[:3], dtype=float).tobytes()
            assert all(type(v) is float for v in y[:3])
            assert check.arrays(x.high) == check.arrays(y.high)
            assert y.high.flags.owndata and not np.shares_memory(y.high, v.times)
            masks.append(y.high)
    assert len(set(map(id, masks))) == len(masks)
    assert before == snapshot()
    return out, actual, added


@pytest.mark.parametrize("seed", range(7))
def test_random_partitions_at_every_supported_length(seed):
    sizes = np.random.default_rng(seed).permutation(65).tolist()
    v = sample(sizes, seed)
    for a in v:
        a.flags.writeable = False
    equal(v, partition(v, seed))


@pytest.mark.parametrize(
    "sizes", [[], [0], [1], [0, 1, 0, 0, 1], [0, 2, 0, 1, 3, 0], [0, 3, 0, 0, 1, 4, 64, 0, 0]]
)
@pytest.mark.parametrize("tile", [1, 3, 2048])
def test_empty_singleton_and_tile_boundaries(monkeypatch, sizes, tile):
    monkeypatch.setattr(batch, "CHUNK", tile)
    v = sample(sizes)
    equal(v, partition(v))


@pytest.mark.parametrize(
    "high,cut", [(np.nextafter(35.0, 0.0), False), (35.0, False), (np.nextafter(35.0, 40.0), True)]
)
def test_strict_five_sigma_threshold_at_one_ulp(high, cut):
    v = sample([2])
    v.flux[:] = [10.0, high]
    v.errors[:] = [3.0, 4.0]
    _, states, alerts = equal(v, partition(v))
    assert states[0][0].high.tolist() == [False, cut]
    assert (alerts[0] is not None) == cut


def test_first_tie_runs_scatter_and_variability_equality():
    v = sample([5, 6, 3, 4])
    v.errors[:] = 1.0
    v.flux[:] = [1, 41, 1, 41, 1, 1, 92, 1, 31, 31, 1, 1, 2, 3, 1, 5, 8, 1]
    choices, bases, alerts = equal(v, partition(v))
    assert alerts[0].visit == 1
    assert alerts[1] is None and choices[1].peak.first == v.times[8]
    assert not choices[2].passes
    assert not bases[3][0].high.any()


@pytest.mark.parametrize(
    "bad",
    [
        "length",
        "too_many",
        "start",
        "end",
        "backwards",
        "missing",
        "one_band",
        "short",
        "date",
        "nan",
        "zero",
        "too_large",
        "non_contiguous",
        "edge_type",
        "edge_count",
        "empty",
        "nan_edge",
        "last",
        "first",
        "counts",
        "channels",
        "error_dtype",
        "parent_dtype",
        "not_sorted",
    ],
)
def test_unsupported_input_is_rejected_before_publication(bad):
    v = sample([0, 1, 5])
    edges = partition(v)
    if bad == "length":
        edges.pop()
    elif bad == "too_many":
        v = sample([65])
        edges = partition(v)
    elif bad == "start":
        v.offsets[0] = 1
    elif bad == "end":
        v.offsets[-1] -= 1
    elif bad == "backwards":
        v.offsets[1] = 2
    elif bad == "missing":
        edges[2] = None
    elif bad == "one_band":
        edges[2] = edges[2][:1]
    elif bad == "short":
        edges[1] = edges[2]
    elif bad == "date":
        v.times[-1] = np.inf
    elif bad == "nan":
        v.flux[0, -1] = np.nan
    elif bad == "zero":
        v.errors[0, 0] = 0
    elif bad == "too_large":
        v.errors[1, -1] = 1.1e12
    elif bad == "non_contiguous":
        v = v._replace(flux=v.flux[:, ::-1])
    elif bad == "edge_type":
        edges[2] = tuple(x.astype("f") for x in edges[2])
    elif bad == "edge_count":
        edges[2] = (edges[2][0], np.r_[edges[2][1], v.times[-1]])
    elif bad == "empty":
        edges[2][0][2] = edges[2][0][1]
    elif bad == "nan_edge":
        edges[2][1][2] = np.nan
    elif bad == "last":
        edges[2][1][-1] += 1.0
    elif bad == "first":
        edges[2][0][0] -= 1.0
    elif bad == "counts":
        v = v._replace(counts=v.counts[:-1])
    elif bad == "channels":
        v = v._replace(flux=v.flux[:1])
    elif bad == "error_dtype":
        v = v._replace(errors=v.errors.astype("f"))
    elif bad == "parent_dtype":
        v = v._replace(parents=v.parents.astype("i"))
    elif bad == "not_sorted":
        v.times[-1] = v.times[-2]
    with pytest.raises(ValueError):
        batch.review(v, edges)


@pytest.mark.parametrize("solver", [bayesian_blocks, app.bayesian_blocks])
def test_observed_and_injected_curves_retain_exact_partition_and_recovery(solver):
    v = search.visits(True)
    fields = search.fields(v)
    c = search.calendar(fields)
    test = search.batch(v, fields, c)
    edges = app.fit(test, solver)
    result = equal(test, edges)
    kinds, ticks = search.score(len(fields.parents), c, result[0], result[2])
    checked = search.Result(c, test, edges, *result, kinds, ticks)
    assert audit.fingerprint(checked) == audit.fingerprint(
        search.finish(test, c, edges, len(fields.parents))
    )
    assert len(test.parents) > 0 and np.any(kinds == search.NEW)


@pytest.mark.parametrize("group", study.GROUPS)
def test_even_position_and_carryover_balance(group):
    plan = study.schedule(group, False)
    assert plan[:4] == study.schedule(group, True)
    assert plan[4:12] == [[0, a] for a in study.ARMS]
    for offset in range(0, 8 * study.GROUPS[group], 8):
        rows = [[a for i, a in plan if i == j] for j in range(offset + 1, offset + 9)]
        assert all(Counter(row) == Counter(study.ARMS) for row in rows)
        assert all(Counter(col) == Counter(study.ARMS) for col in zip(*rows, strict=True))
        assert Counter(p for row in rows for p in itertools.pairwise(row)) == Counter(
            itertools.permutations(study.ARMS, 2)
        )
    assert all(math.isfinite(x) for x in worker.measure([(i, i * 2) for i in range(5)]).values())
    assert worker.measure([(i, i * 2) for i in range(5)])["wall"] == 8
    assert {study.strategy(arm) for arm in study.PRIMARY} == set(
        itertools.product([True, False], repeat=2)
    )


def test_hosts_file_and_worker_output_match_the_original_writer(tmp_path):
    parents = np.array([5, 21, 48, 60])
    rows = np.zeros(3 * 9 * 3, dtype=app.FIELDS)
    rows["parent"] = np.repeat(parents[1:], 9 * 3)
    rows["mjd"] = np.tile((55205.0 + 180.0 * np.arange(9)).repeat(3), 3) + np.tile(
        [0.0, 0.1, 0.2], 27
    )
    rows["allwise"], rows["cc"] = 1, b"00"
    mag = np.full((3, 9), 12.0)
    mag[0, 3:5], mag[1, 6] = 11.0, 10.5
    rows["w1"] = rows["w2"] = mag.ravel().repeat(3)
    rows["e1"] = rows["e2"] = 0.04
    path, reference, target = (
        tmp_path / "v.fits",
        tmp_path / "reference.csv",
        tmp_path / "batch.csv",
    )
    assert convert.build(path, parents, rows)
    assert wise_followup.run(path, reference) == batch.run(path, target, bayesian_blocks) == (1, 1)
    assert target.read_bytes() == reference.read_bytes()
    with pytest.raises(FileExistsError):
        batch.run(path, target)
    assert target.read_bytes() == reference.read_bytes()
    results = []
    for i, arm in enumerate(study.PRIMARY):
        rust, batched = study.strategy(arm)
        solver = bayesian_blocks if rust else app.bayesian_blocks
        out = tmp_path / f"{i}.csv"
        points = []
        result, _ = worker.evaluate(
            "hosts", path, solver, batched, out, lambda: points.append(None)
        )
        assert len(points) == 5 and out.read_bytes() == reference.read_bytes()
        checks = worker.fingerprint("hosts", path, result, out, True)
        study.check_result("hosts", checks, True)
        results.append(checks)
    assert results == [results[0]] * 4
