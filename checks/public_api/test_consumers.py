"""Additional observations for the distinct callable names in the release survey."""

import io
import warnings
from datetime import datetime
from importlib import import_module

import numpy as np
import pandas as pd
import pytest
from astropy import units as u
from astropy.io.registry import IORegistryError
from astropy.table import Table
from astropy.time import core

import rastropy


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2024, 2, 29, 12, 34, 56, 123000, tzinfo=tz)


def array(a):
    return str(a.dtype), a.shape, np.asarray(a).tobytes(), str(getattr(a, "unit", None))


def state(t):
    assert isinstance(t, Table)
    return (
        t.colnames,
        dict(t.meta),
        [(array(t[k]), np.asarray(getattr(t[k], "mask", [])).tobytes()) for k in t.colnames],
    )


def observe(package, target, bad):
    family, path = target.split(".", 1)
    fn = import_module(package + "." + family)
    for part in path.split("."):
        fn = getattr(fn, part)
    if target.endswith(".read"):
        f = io.BytesIO(b"id,x\n1,4.5\n2,5.2\n")
        data = fn(f, format="ascii.csv" if not bad else "bad-format")
        return state(data), f.closed, f.tell()
    if target.endswith("from_pandas"):
        frame = pd.DataFrame(dict(id=[1, 2], x=[2.0, np.nan]))
        return state(fn(frame, units={"x": u.m} if not bad else 1))
    if target.endswith("QTable"):
        return state(fn(dict(index=[1, 2], x=[1, 2] * u.m if not bad else [1, 2, 3] * u.m)))
    if target == "time.Time.now":
        t = fn()
        return (t.jd1.hex(), t.jd2.hex(), t.scale, t.format, t.isot)
    if target == "table.join":
        left = Table(dict(id=[3, 2, 2, 1], x=[4, 5, 6, 7]))
        right = Table(dict(id=[1, 3, 2], y=[40, 50, 60]))
        saved = state(left), state(right)
        try:
            out = fn(left, right, keys="missing" if bad else "id")
        finally:
            assert saved == (state(left), state(right))
        return state(out)
    assert target == "nddata.block_reduce"
    image = np.arange(133 * 129, dtype="f8").reshape(133, 129)
    return array(fn(image, (2, 0) if bad else (2, 3))), array(image)


@pytest.mark.parametrize(
    "target",
    [
        "table.Table.read",
        "table.QTable",
        "table.QTable.read",
        "table.Table.from_pandas",
        "time.Time.now",
        "nddata.block_reduce",
        "table.join",
    ],
)
@pytest.mark.parametrize("backend", ["astropy", "auto"])
def test_other_distinct_targets(target, backend, monkeypatch):
    if target == "time.Time.now":
        monkeypatch.setattr(core, "datetime", Fixed)
    for bad in [False] if target == "time.Time.now" else [False, True]:

        def call(pkg):
            with warnings.catch_warnings(record=True) as log:
                warnings.simplefilter("always")
                try:
                    result = observe(pkg, target, bad)
                except (
                    ValueError,
                    TypeError,
                    KeyError,
                    AttributeError,
                    OSError,
                    IORegistryError,
                ) as e:
                    if not bad:
                        raise
                    result = (type(e), str(e))
                return result, [(w.category, str(w.message)) for w in log]

        oracle = call("astropy")
        with rastropy.use_backend(backend):
            assert call("rastropy") == oracle
