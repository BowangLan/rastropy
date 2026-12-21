"""Complete-grid balancing, dispatch and coverage controls for both Rust builds."""

from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest

from docs.benchmarks.bls_complete import study, worker
from docs.benchmarks.development275.schedule import ENV, ROOT, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest


def test_visit_balance_is_within_star_and_shard():
    schedules = [study.schedule(i, False) for i in range(study.SHARDS)]
    rows = sum(schedules, [])
    assert len(rows) == 528 == len({tuple(r) for r in rows})
    for shard, plan in enumerate(schedules):
        assert all(i % study.SHARDS == shard for i, _, _ in plan)
    for index in range(33):
        orders = [[a for i, k, a in rows if i == index and k == name] for name in study.SETTINGS]
        assert all(Counter(row) == Counter(study.ARMS) for row in orders)
        assert all(Counter(col) == Counter(study.ARMS) for col in zip(*orders, strict=True))
        assert Counter(pair for row in orders for pair in pairwise(row)) == Counter(
            permutations(study.ARMS, 2)
        )
    assert len(study.schedule(0, True)) == 12


@pytest.mark.parametrize("shard", [True, -1, 5, 0.5])
def test_invalid_shards(shard):
    with pytest.raises(ValueError, match="shard"):
        study.schedule(shard, False)


def series(n, span):
    t = np.linspace(0.0, span, n)
    noise = np.random.default_rng(2317)
    return study.population.base.signals.LightCurve(
        t, noise.normal(0.0, 0.25, n), noise.uniform(0.2, 0.3, n), {}
    )


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("n", [32, 47, 100, 250, 251, 270, 1000])
def test_independent_boundary_including_partial_last_block(n, band):
    for days in [5.5555, 5.555555555555556, 11.115]:
        row = series(n, days)
        p, w, _ = study.pilot.grid(band, days)
        expected = int((np.ceil(p / (min(w) / 10)) < 8 * n).sum())
        for use in (False, True):
            assert study.count_without_grid(row, band, use) == (len(p), expected)
            assert study.dense_count(row, p, w, use) == expected
        flat = row._replace(flux=np.zeros(n))
        assert study.count_without_grid(flat, band, True) == (len(p), 0)


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("setting", study.SETTINGS)
def test_measurement_records_compare_all_outputs(band, setting):
    import rastropy

    observations = series(301, 0.1)
    timings = {}
    original, route, counts = worker.search(observations, band, setting, None, timings, False)
    assert route is None and timings == {}
    fast, route, other = worker.search(observations, band, setting, rastropy, timings, True)
    assert route == [1, 0, 1, True] and canonical(fast) == canonical(original)
    assert other == counts == study.dimensions(observations, setting)[band]
    assert set(timings) == {band, band + "_grid"}
    assert all(set(pair) == {"cpu", "wall"} and min(pair.values()) > 0 for pair in timings.values())
    study.population.check_band(band, fast, observations, study.pilot.SETTINGS[setting][1])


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
        shard=0,
        host=host,
        practice=False,
        plan=study.schedule(0, False),
        hardware=dict(models=["model"], flags=sorted(study.pilot.FEATURES), eligible=True, cpus=1),
        binaries={
            k: dict(wheel=f * 64, native=n * 64)
            for k, f, n in [("wide", "a", "b"), ("avx2", "c", "d")]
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
    tables = study.pilot.BANDS
    v = dict(
        pid=73,
        arm="wide",
        index=0,
        setting=study.SETTINGS[0],
        host=host,
        stack=study.pilot.scores.STACK,
        warnings=[],
        build=build,
        kib=15,
        native="b" * 64,
        wide=124,
        timings={
            s: dict(cpu=100, wall=102) for s in ("read", "short_grid", "short", "long_grid", "long")
        },
        routes={k: [1, 0, 1, True] for k in tables},
        outcome=digest(b"check"),
    )
    return header, v


@pytest.mark.parametrize(
    "field",
    [
        "arm",
        "index",
        "setting",
        "pid",
        "warnings",
        "kib",
        "wide",
        "native",
        "timings",
        "routes",
        "outcome",
        "stack",
        "clock",
        "mode",
    ],
)
def test_reject_mutated_visit(field):
    head, row = simulated()
    index = head["plan"].index([0, study.SETTINGS[0], "wide"])

    def check():
        study.check_head(head)
        study.validate(head, row, index, {42}, digest(b"check"), 124)

    check()
    if field == "clock":
        row["timings"]["long"]["cpu"] = True
    elif field == "mode":
        head["hardware"]["eligible"] = False
    else:
        row[field] = dict(
            arm="control",
            index=False,
            setting="other",
            pid=42,
            warnings=["oops"],
            kib=-1,
            wide=123,
            native="d" * 64,
            timings={},
            routes={},
            outcome=digest(b"other"),
            stack="f" * 64,
        )[field]
    with pytest.raises(ValueError):
        check()
