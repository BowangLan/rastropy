"""Check the benchmark design independently of any hosted clocks."""

from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import pytest

from docs.benchmarks.gaussian_pruning import long, study


def test_design_gives_each_worker_equal_precedence_and_position():
    schedule = study.schedule()
    assert len(schedule) == 13
    assert schedule[0] == list(study.ARM)
    for start in (1, 7):
        rows = schedule[start : start + 6]
        for row in (*rows, *zip(*rows, strict=True)):
            assert sorted(row) == sorted(study.ARM)
        adjacent = Counter(pair for row in rows for pair in pairwise(row))
        assert adjacent == Counter(permutations(study.ARM, 2))


def test_long_controls_share_every_draw_except_for_the_box():
    ((t, x, s),) = long.samples("quiet50")
    ((other, dipped, sigma),) = long.samples("dip50")
    assert len(t) == len(s) == len(x) == 50_000
    assert np.all(np.diff(t) > 0) and np.all((s >= 0.65) & (s < 1.55))
    assert t.tobytes() == other.tobytes() and s.tobytes() == sigma.tobytes()
    expected = x.copy()
    expected[23500:23680] -= 0.9
    assert expected.tobytes() == dipped.tobytes()
    with pytest.raises(ValueError, match="simulation"):
        long.samples("unknown")


def frame(case):
    row = {
        "index": 1,
        "warmup": False,
        "order": study.schedule()[1],
        "arms": {},
    }
    for arm, engine in study.ARM.items():
        visit = {
            "rust": study.base.COUNTS.get(case, 1) if engine else 0,
            "kib": 1,
            "digest": "a" * 64,
            "timings": dict(cpu=3, wall=4, fit_cpu=1, fit_wall=2),
        }
        row["arms"][arm] = [deepcopy(visit) for _ in range(study.BATCH[case])]
    return row


@pytest.mark.parametrize("case", study.CASES)
def test_all_batches_fail_closed(case):
    def check(row):
        study.verify_frame(case, row, "a" * 64, 1)

    original = frame(case)
    check(original)
    for arm in study.ARM:
        changed = deepcopy(original)
        changed["arms"][arm].pop()
        with pytest.raises(ValueError, match="batch size"):
            check(changed)
        for key, value in (("digest", "b" * 64), ("rust", -1), ("kib", 0)):
            changed = deepcopy(original)
            changed["arms"][arm][-1][key] = value
            with pytest.raises(ValueError):
                check(changed)
        for clock, value in (("wall", 0), ("fit_cpu", -1), ("fit_wall", 5), ("cpu", True)):
            changed = deepcopy(original)
            changed["arms"][arm][-1]["timings"][clock] = value
            with pytest.raises(ValueError, match="clock"):
                check(changed)
    for key, value in (("index", 0), ("order", original["order"][::-1]), ("warmup", True)):
        with pytest.raises(ValueError):
            check({**original, key: value})
