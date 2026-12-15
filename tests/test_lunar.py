"""Check the actual Astroplan consumer and adversarial changes to its records."""

from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import pytest

from benchmarks import lunar as m


@pytest.mark.parametrize("tier", m.SIZES)
def test_order_and_carryover(tier):
    plan = m.jobs(tier)
    by_round = [[k for i, k in plan if i == r] for r in range(1, 11)]
    assert len(plan) == 50
    assert all(set(block) == set(m.ARMS) for block in by_round)
    assert all(Counter(pos) == Counter(m.ARMS * 2) for pos in zip(*by_round, strict=True))
    edges = Counter(pair for row in by_round for pair in pairwise(row))
    assert edges == Counter({pair: 2 for pair in permutations(m.ARMS, 2)})
    with pytest.raises(ValueError):
        m.jobs(tier, 9)


def test_consumer(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    moon = pytest.importorskip("astroplan.moon")
    from astropy.utils import iers

    before = moon.get_body, moon.get_sun
    n = 1024
    monkeypatch.setitem(m.SIZES, "small", (n, 5))
    x = np.resize([56686.0, 57753.999995, 57754.0, 57754.125, 58888.25], n)
    path = tmp_path / "epochs.parquet"
    pq.write_table(pa.table({"mjd": x}), path)
    baseline = {}
    with iers.conf.set_temp("auto_download", False):
        for role in m.ARMS:
            row = m.trial(path, n, role)
            row.update(
                tier="small", arm=role, native="f" * 64 if role in ("scope", "local") else None
            )
            m.validate(row, baseline, "small", role)
            assert (moon.get_body, moon.get_sun) == before
            bad = deepcopy(row)
            bad["observations"]["output"][-1] = "0" * 64
            with pytest.raises(ValueError, match="observations"):
                m.validate(bad, baseline, "small", role)
            bad = deepcopy(row)
            bad["observations"]["time"]["cache"] = []
            with pytest.raises(ValueError, match="observations"):
                m.validate(bad, baseline, "small", role)
            if role in ("scope", "local"):
                with pytest.raises(ValueError, match="route"):
                    m.validate(dict(row, routes=[]), baseline, "small", role)
        assert baseline["full"]["time"] != baseline["unique"]["time"]
        with pytest.raises(FileNotFoundError):
            m.trial(path.with_name("missing.parquet"), n, "local")
        assert (moon.get_body, moon.get_sun) == before
