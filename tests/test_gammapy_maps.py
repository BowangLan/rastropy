"""Behavior of the optional map geometry memo against pinned Gammapy."""

import copy
import copyreg
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
from astropy.wcs import WCS

import rastropy as rt

pytest.importorskip("gammapy")
from gammapy.maps import MapAxis, RegionGeom, RegionNDMap  # noqa: E402
from regions import CircleSkyRegion  # noqa: E402

from rastropy import _gammapy_maps as impl  # noqa: E402


def spectrum(n=1, frame="icrs"):
    center = SkyCoord(83, 22, unit="deg", frame=frame)
    region = CircleSkyRegion(center, Angle(0.1, "deg"))
    axis = MapAxis.from_energy_bounds(0.1 * u.TeV, 100 * u.TeV, n)
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    g = RegionGeom(region, [axis], w)
    m = RegionNDMap(g, np.arange(n, dtype="f8").reshape(n, 1, 1), unit="ct")
    m.meta["obs"] = [23523]
    return m


def run(m, active, **kwargs):
    before = vars(RegionNDMap).get("_init_copy")
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as dispatch,
        rt.accelerate_gammapy_regions(maps=True) if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        result = m.copy(**kwargs)
    assert vars(RegionNDMap).get("_init_copy") is before
    return (
        result,
        [(w.category, str(w.message)) for w in log],
        dispatch.get((impl._OP, "rust", "geometry"), 0),
    )


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("bins", [1, 2, 27, 1024])
@pytest.mark.parametrize("warm", [True, False])
def test_map_private_state_and_aliases(frame, bins, warm):
    m = spectrum(bins, frame)
    axis = m.geom.axes[0]
    if warm:
        m.geom.wcs.pixel_to_world(0, 0)
        axis.coord_to_pix(axis.edges)
    # Same object twice within the geometry, and in a fresh memo for meta.
    m.geom.region.meta["tag"] = [axis._nodes, axis._nodes, m.geom._binsz_wcs]
    m.meta["axis"] = axis._nodes
    original = pickle.dumps(m)
    ref, w1, _ = run(m, False)
    fast, w2, hits = run(m, True)
    assert hits == 1 and w1 == w2
    assert pickle.dumps(ref) == pickle.dumps(fast)
    a = fast.geom.axes[0]
    one, two, scale = fast.geom.region.meta["tag"]
    assert a._nodes is one is two and one is not fast.meta["axis"]
    assert scale is fast.geom._binsz_wcs and scale is not m.geom._binsz_wcs
    assert not np.shares_memory(one, axis._nodes)
    assert not np.shares_memory(m.data, fast.data)
    assert m.geom.wcs.wcs is not fast.geom.wcs.wcs
    fast.geom.wcs.wcs.crpix[0] += 1
    fast.geom.region.radius = Angle(0.2, "deg")
    one[0] = 100
    fast.data[...] = -1
    fast.meta["obs"].append(23526)
    assert original == pickle.dumps(m)


@pytest.mark.parametrize("kind", ["f4", "f8"])
@pytest.mark.parametrize("layout", ["scalar", "empty", "reverse", "unaligned", "stride0", "max"])
def test_numeric_copy_boundaries(kind, layout):
    raw = np.arange(8192, dtype=kind)
    x = {
        "scalar": raw[:1].reshape(()),
        "empty": raw[:0],
        "reverse": raw[::-2],
        "unaligned": np.ndarray((8,), dtype=kind, buffer=bytearray(65), offset=1),
        "stride0": np.broadcast_to(raw[:1], (4,)),
        "max": raw,
    }[layout]
    x.flags.writeable = False
    m = spectrum()
    m.geom.region.meta["tag"] = [x, u.Quantity(x, "deg", copy=False)]
    ref = run(m, False)[0]
    fast, _, hits = run(m, True)
    assert hits == 1
    for a, b in zip(ref.geom.region.meta["tag"], fast.geom.region.meta["tag"], strict=True):
        assert type(a) is type(b) and a.shape == b.shape and a.strides == b.strides
        assert a.dtype == b.dtype and np.asarray(a).tobytes() == np.asarray(b).tobytes()
        assert str(a.flags) == str(b.flags) and not np.shares_memory(b, x)


@pytest.mark.parametrize(
    "value",
    [
        np.empty(8193),
        np.ones((2, 2)),
        np.arange(5),
        np.zeros(4, dtype=object),
        np.ones(8, dtype=">f8"),
        np.ma.array([1.0]),
    ],
)
def test_unreviewed_arrays_replay(value):
    m = spectrum()
    m.geom.region.meta["tag"] = [value]
    ref = run(m, False)[0]
    actual, _, hits = run(m, True)
    assert not hits and pickle.dumps(ref) == pickle.dumps(actual)


def test_protocol_and_scope_restoration(monkeypatch):
    m = spectrum()
    initial = RegionNDMap._init_copy
    with rt.accelerate_gammapy_regions():
        assert RegionNDMap._init_copy is initial
    with rt.accelerate_gammapy_regions(maps=True):
        wrapper = RegionNDMap._init_copy
        assert wrapper is not initial
        with rt.accelerate_gammapy_regions(maps=True):
            assert RegionNDMap._init_copy is wrapper
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(run, m, False).result()[2]
        with monkeypatch.context() as k:
            k.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert not run(m, False)[2]
        with monkeypatch.context() as k:
            k.setitem(copyreg.dispatch_table, MapAxis, lambda a: a.__reduce_ex__(4))
            assert not run(m, False)[2]
        with monkeypatch.context() as k:
            k.setitem(copy._deepcopy_dispatch, MapAxis, lambda a, memo: a)
            obj, _, hits = run(m, False)
            assert obj.geom.axes[0] is m.geom.axes[0] and not hits
    assert RegionNDMap._init_copy is initial


def test_callbacks_cycles_and_failures():
    m = spectrum()

    class Broken:
        def __deepcopy__(self, memo):
            events.append("copy")
            raise LookupError("custom axis")

    m.geom.axes[0].hook = Broken()
    for active in (False, True):
        events = []
        with pytest.raises(LookupError, match="custom axis"):
            run(m, active)
        assert events == ["copy"] and "_init_copy" not in vars(RegionNDMap)
    del m.geom.axes[0].hook
    loop = []
    loop.append(loop)
    m.geom.region.meta["tag"] = loop
    o, _, hits = run(m, True)
    out = o.geom.region.meta["tag"]
    assert not hits and out[0] is out and out is not loop
    del m.geom.region.meta["tag"]
    assert not run(m, True, meta={"note": "override"})[2]
    for active in (False, True):
        with pytest.raises(ValueError, match="Can't copy and change data size"):
            run(m, active, geom=spectrum(3).geom)


def partitions(n):
    """Restricted growth strings enumerate equality relations once each."""
    if n == 1:
        yield (0,)
        return
    for labels in partitions(n - 1):
        for label in range(max(labels) + 2):
            yield (*labels, label)


def test_all_alias_relations_across_region_axes_and_wcs():
    # Five slots straddle two Rust roots and the Python WCS continuation.
    # A sixth reference in map metadata must use an independent copy memo.
    cases = set(partitions(5))
    assert len(cases) == 52  # Bell(5)

    def view(m):
        g = m.geom
        return [*g.region.meta["tag"], g.axes[0].a, g.axes[0].b, g.wcs._init_kwargs["test"]]

    def relation(items):
        return [[x is y for x in items] for y in items]

    with rt.capture_dispatch() as dispatch, rt.accelerate_gammapy_regions(maps=True):
        for labels in sorted(cases):
            m = spectrum()
            # All values are equal so implementing the plan by equality would fail.
            pool = [np.array([0.125, 1.0]) for _ in range(5)]
            values = [pool[i] for i in labels]
            m.geom.region.meta["tag"] = values[:2]
            m.geom.axes[0].a, m.geom.axes[0].b = values[2:4]
            m.geom.wcs._init_kwargs["test"] = values[4]
            m.meta["again"] = values[0]
            with rt.use_backend("astropy"):
                reference = m.copy()
            actual = m.copy()
            assert relation(view(actual)) == relation(view(reference)) == relation(values)
            for clone in (reference, actual):
                first = view(clone)[0]
                first[0] = -1
                assert clone.meta["again"][0] == 0.125
                assert [a[0] for a in view(clone)] == [-1 if i == 0 else 0.125 for i in labels]
            assert all(a[0] == 0.125 for a in values)
    assert dispatch[impl._OP, "rust", "geometry"] == len(cases)
