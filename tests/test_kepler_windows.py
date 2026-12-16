"""The Kepler example uses Astropy imports unchanged in both runs."""

from contextlib import nullcontext

import numpy as np
import pytest
from astropy.table import Table
from astropy.time import Time

import rastropy as rt
from examples import kepler_windows as demo


def test_interval_and_epoch_order():
    # Exact endpoint, prior cycle, single epoch in interval, no epoch in interval.
    p = np.array([730.0, 500.0, 2000.0, 2000.0])
    e = np.array([131.0, 631.0, 600.0, 1591.0])
    idx, cycle = demo.cycles(p, e)
    np.testing.assert_array_equal(idx, [0, 0, 1, 1, 1, 2])
    np.testing.assert_array_equal(cycle, [0, 1, -1, 0, 1, 0])
    data = np.array(["A", "B", "C", "D"]), p, e, np.ones(4)
    with pytest.raises(ValueError, match="Select"):
        demo.table(data, 5)


def test_fits_roundtrip(tmp_path):
    data = (
        np.array(["K1", "K2", "K3"]),
        np.array([0.48, 3.89, 28.4]),
        np.array([128.137, 139.75071, 164.23]),
        np.array([3.12, 4.89, 5.0]),
    )
    outputs = []
    for mode in ("stock", "scoped"):
        with rt.accelerate_time_scales() if mode == "scoped" else nullcontext():
            table = demo.table(data, 3)
        path = tmp_path / (mode + ".fits")
        table.write(path)
        parsed = Table.read(path)
        assert parsed.meta["TIMESYS"] == "TDB"
        for name in table.colnames[2:]:
            assert table[name].unit == parsed[name].unit
            assert parsed[name].astype("f8").tobytes() == table[name].tobytes()
        mid = Time(parsed["center_jd1"], parsed["center_jd2"], scale="tdb", format="jd")
        assert mid.jd.min() >= 2454833 + demo.START and mid.jd.max() < 2454833 + demo.STOP
        outputs.append(path.read_bytes())
    assert outputs[0] == outputs[1]


def test_invalid_catalog(tmp_path):
    f = tmp_path / "incomplete.csv"
    f.write_bytes(b"unrecognized")
    with pytest.raises(ValueError, match="pinned"):
        demo.read(f)
