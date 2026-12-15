"""Call Rubin Butler's unmodified sorting utility with original Astropy imports."""

import os
import warnings
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pytest
from astropy.table import QTable, Table
from experiment import digest, prepare, stamp
from lsst.daf.butler import DimensionUniverse
from lsst.daf.butler.cli.utils import sortAstropyTable

import rastropy
from benchmarks.ztf import PINNED_REFERENCE


@pytest.fixture(scope="module")
def shard():
    source = Path(os.environ["ZTF_SHARD"])
    assert digest(source) == PINNED_REFERENCE["sha256"]
    assert version("lsst-daf-butler") == "29.0.1"
    assert (
        Path(rastropy.__file__).resolve().parent
        == Path(os.environ["WHEEL_ROOT"]).resolve() / "rastropy"
    )
    return source


def state(t):
    return (
        list(t.colnames),
        dict(t.meta),
        [
            (c.name, type(c), c.info.unit, c.info.description, c.flags.num, c.strides, stamp(c))
            for c in t.columns.values()
        ],
    )


def exercise(cls, values, dimensions, keys, path):
    def make():
        t = cls(values, copy=True, meta={"test": "Butler"})
        t.columns[-1].info.description = "witness"
        return t

    def observe(t):
        old = tuple(t.columns.values())
        opts = None if keys is None else keys.copy()
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                result = sortAstropyTable(t, dimensions, sort_first=opts)
            except Exception as exc:
                outcome = type(exc), str(exc)
            else:
                assert result is t
                outcome = None
        assert opts == keys and all(a is b for a, b in zip(old, t.columns.values(), strict=True))
        return outcome, [(w.category, str(w.message)) for w in seen], state(t)

    saved = Table.argsort
    stock = observe(make())
    with rastropy.capture_dispatch() as calls, rastropy.accelerate_table_sort() as scope:
        got = observe(make())
    assert stock == got and scope.restored and saved is Table.argsort
    assert scope.accepted == int(path is not None)
    assert calls == ({("table.argsort", "rust", path): 1} if path else {})
    return got[0]


@pytest.mark.parametrize(
    "tier,route",
    [
        ("medium", "chronological"),
        ("large", "chronological"),
        ("detector", "ranked"),
        ("sky", "radix"),
    ],
)
def test_ztf(shard, tier, route):
    arrays, keys, _ = prepare(shard, tier)
    # The utility has no kind parameter. Its default unstable sort on the
    # detector catalog must therefore reproduce the original tied permutation.
    assert exercise(Table, arrays, [], keys + [keys[0]], route) is None


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize(
    "case", ["spatial", "temporal", "text", "missing", "small", "multi", "tied"]
)
def test_registry_dimensions(shard, cls, case):
    universe = DimensionUniverse()
    rng = np.random.default_rng(245)
    n = 4095 if case == "small" else 8192
    values = dict(
        detector=rng.integers(0, 4, n),
        htm7=rng.integers(1024, 8192, n),
        visit=rng.permutation(n),
        instrument=np.full(n, "Cam"),
        id=np.arange(n),
    )
    names = ["detector", "htm7"]
    first = None
    path = "ranked"
    if case == "temporal":
        names = ["detector", "visit"]
        path = None
    elif case == "text":
        names = ["instrument", "htm7"]
        path = None
    elif case == "missing":
        del values["htm7"]
        path = None
    elif case == "multi":
        first = ["visit", "htm7", "visit"]
        path = "radix"
    elif case == "small":
        path = None
    elif case == "tied":
        values["htm7"][:] = 1024
        first = ["htm7"]
    error = exercise(cls, values, [universe[k] for k in names], first, path)
    if case == "missing":
        assert error is not None
    else:
        assert error is None
