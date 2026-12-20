"""Exercise the public cone-search recipe on small deterministic Parquet files."""

from contextlib import nullcontext
from importlib import import_module

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
from astropy.table import QTable

import rastropy as rt
from rastropy.coordinates import _angle_lists

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
example = import_module("examples.ztf_angle_lists")
READY = _angle_lists._SUPPORTED and rt._native.short_stack_fp_supported()


@pytest.fixture
def catalog(tmp_path):
    def write(ra, dec):
        path = tmp_path / "positions.parquet"
        data = pa.table(
            {
                "objdec": pa.array(dec, type=pa.float32()),
                "objectid": pa.array(np.arange(2**56, 2**56 + len(ra)), type=pa.int64()),
                "objra": pa.array(ra, type=pa.float32()),
                "extra": [None] * len(ra),
            }
        )
        pq.write_table(data, path, row_group_size=13)
        return path

    return write


@pytest.mark.parametrize("case", ["all", "none", "mixed", "short", "cross"])
def test_verified_fits_catalog(tmp_path, catalog, case):
    rows = 15 if case == "short" else 72
    ra = np.linspace(13.0, 22.0, rows + 7, dtype=np.float32)
    dec = np.full_like(ra, -28.0)
    if case == "all":
        ra[:] = 17.0
    elif case == "none":
        ra[:] = 24.0
    elif case == "cross":
        ra[11] = -343.0
    dec[0] = -26.0
    path = catalog(ra, dec)
    saved = path.read_bytes()
    ids, x, y = example.read_columns(path, rows)
    assert x == ra[:rows].tolist() and y == dec[:rows].tolist()
    assert type(x[0]) is type(y[0]) is float
    assert len(ids) == rows
    origin = SkyCoord(17.0, -28.0, unit=u.deg)
    targets = SkyCoord(x, y, unit=u.deg)
    radius = targets.separation(origin)
    mask = radius <= 2 * u.deg
    original = None
    new = vars(Angle)["__new__"]
    for mode in ("stock", "scoped", "array", "disabled"):
        dest = tmp_path / f"{mode}.fits"
        active = mode in ("scoped", "disabled")
        context = rt.accelerate_angle_lists if active else nullcontext
        backend = rt.use_backend("astropy") if mode == "disabled" else nullcontext()
        with backend, rt.capture_dispatch() as calls, context():
            t = example.cone_search(path, dest, rows, array=mode == "array")
        assert vars(Angle)["__new__"] is new
        assert type(t) is QTable and t.colnames == ["objectid", "ra", "dec", "radius"]
        assert np.array_equal(t["objectid"], ids[mask])
        assert t["radius"].unit is u.deg
        assert t["radius"].value.tobytes() == radius.value[mask].tobytes()
        for name in ("ra", "dec", "radius"):
            assert t[name].dtype == np.dtype(np.float64)
            assert t[name].info.parent_table is t
        if original is None:
            original = dest.read_bytes()
        assert dest.read_bytes() == original
        assert path.read_bytes() == saved
        run = READY and mode == "scoped" and rows >= 32
        assert calls[("coordinates.Longitude", "rust", "numeric list")] == int(
            run and case != "cross"
        )
        assert calls[("coordinates.Latitude", "rust", "numeric list")] == int(run)
        with pytest.raises(OSError, match="already exists"):
            example.cone_search(path, dest, rows)
        assert dest.read_bytes() == original


@pytest.mark.parametrize("rows", [-1, 0, 41])
def test_invalid_sizes_do_not_write(tmp_path, catalog, rows):
    path = catalog([17.0] * 40, [-28.0] * 40)
    output = tmp_path / "unused.fits"
    with rt.accelerate_angle_lists(), pytest.raises(ValueError, match="outside the catalog"):
        example.cone_search(path, output, rows)
    assert not output.exists()


def test_bad_latitude_preserves_failure(tmp_path, catalog):
    path = catalog([17.0] * 40, [-28.0] * 39 + [-94.0])
    dest = tmp_path / "unused.fits"
    messages = []
    for ctx in (nullcontext, rt.accelerate_angle_lists):
        with ctx(), pytest.raises(ValueError) as error:
            example.cone_search(path, dest, 40)
        messages.append(str(error.value))
    assert messages[0] == messages[1] and "Latitude" in messages[0]
    assert not dest.exists()
