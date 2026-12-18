"""Differential geometry copies, including cache aliases and copy hooks."""

import copy
import copyreg
import operator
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
from gammapy.maps import MapAxis, RegionGeom  # noqa: E402
from regions import CircleSkyRegion, CompoundSkyRegion  # noqa: E402

from rastropy import _gammapy_regions as impl  # noqa: E402


def circle(frame="icrs"):
    center = SkyCoord(83.63, 22.01, unit="deg", frame=frame)
    return CircleSkyRegion(center, Angle(396, "arcsec"))


def geometry(region):
    axis = MapAxis.from_energy_bounds(0.1 * u.TeV, 40 * u.TeV, 27)
    return RegionGeom(region, [axis], WCS(naxis=2))


def run(source, enabled, start=2, stop=5):
    binding = vars(RegionGeom).get("_init_copy")
    with (
        rt.capture_dispatch() as calls,
        warnings.catch_warnings(record=True) as log,
        rt.accelerate_gammapy_regions() if enabled else nullcontext(),
    ):
        warnings.simplefilter("always")
        result = source.slice_by_idx({"energy": slice(start, stop)})
    assert vars(RegionGeom).get("_init_copy") is binding
    return result, [(w.category, str(w.message)) for w in log], calls


def hits(log):
    return sum(n for (k, b, _), n in log.items() if k == impl._OP and b == "rust")


@pytest.mark.parametrize("op", [operator.or_, operator.and_, operator.xor])
@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("layout", ["distinct", "alias", "shared_center"])
def test_independent_graphs_and_repeated_children(op, frame, layout):
    first = circle(frame)
    second = first if layout == "alias" else circle(frame)
    if layout == "shared_center":
        second.center = first.center
    tags = ["ON", "OFF"]
    first.meta["tag"] = tags
    second.meta["tag"] = tags
    first.visual["color"] = "cyan"
    region = CompoundSkyRegion(first, second, op)
    original = geometry(region)
    before = pickle.dumps(original.region)
    stock, w1, _ = run(original, False)
    fast, w2, calls = run(original, True)
    assert hits(calls) == 1 and w1 == w2
    assert pickle.dumps(stock.region) == pickle.dumps(fast.region) == before
    assert original.region is region and fast.region is not region
    assert fast.wcs is not original.wcs
    assert fast.wcs.to_header() == stock.wcs.to_header()
    assert fast.axes.names == stock.axes.names
    np.testing.assert_array_equal(fast.axes[0].edges, stock.axes[0].edges)
    a, b = fast.region.region1, fast.region.region2
    assert (a is b) == (layout == "alias")
    assert (a.center is b.center) == (layout != "distinct")
    assert a.meta["tag"] is b.meta["tag"] and a.meta["tag"] is not tags
    assert a.center.frame is not first.center.frame
    assert (
        a.center.frame.cache["representation"][("UnitSphericalRepresentation", False)]
        is a.center.data
    )
    assert not np.shares_memory(first.center.data.lon, a.center.data.lon)
    assert first.center.data.lon.wrap_angle is a.center.data.lon.wrap_angle
    a.meta["tag"].append("changed")
    a.center.data.lon[...] = 12 * u.deg
    a.radius[...] = 2 * u.arcsec
    assert pickle.dumps(original.region) == before
    again, _, _ = run(original, True)
    assert pickle.dumps(again.region) == before


@pytest.mark.parametrize("what", ["cycle", "subclass", "unit", "tuple", "custom", "deep", "cache"])
def test_delegate_unrecognized_graph_without_partial_copies(what):
    events = []

    class Extra:
        def __deepcopy__(self, memo):
            events.append("copy")
            return "copied"

    class Child(CircleSkyRegion):
        pass

    obj = circle()
    if what == "cycle":
        obj.meta["tag"] = [obj]
    elif what == "unit":
        obj.radius.info.name = "line"
    elif what == "subclass":
        obj = Child(obj.center, obj.radius)
    elif what == "tuple":
        obj.meta["tag"] = (["x"],)
    elif what == "custom":
        obj.meta["tag"] = Extra()
    elif what == "cache":
        obj.center.frame.cache["extra"] = np.zeros(1)
    elif what == "deep":
        for _ in range(65):
            obj = obj | circle()
    geom = geometry(obj)
    expected, w1, _ = run(geom, False)
    result, w2, calls = run(geom, True)
    assert hits(calls) == 0 and w1 == w2
    if what == "custom":
        assert events == ["copy", "copy"]
    if what == "cycle":
        assert result.region.meta["tag"][0] is result.region
    if what == "subclass":
        assert type(result.region) is Child
    else:
        assert pickle.dumps(result.region) == pickle.dumps(expected.region)


def test_changed_copy_protocol_and_disabled_context(monkeypatch):
    geom = geometry(circle())
    with rt.capture_dispatch() as calls, rt.accelerate_gammapy_regions():
        with rt.use_backend("astropy"):
            geom.copy()
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(geom.copy).result().region is not geom.region
        replacement = circle()
        assert geom.copy(region=replacement).region is replacement
        assert not calls
        with monkeypatch.context() as m:

            def fail(*args):
                raise ValueError("custom copy")

            m.setattr(SkyCoord, "__deepcopy__", fail, raising=False)
            with pytest.raises(ValueError, match="custom copy"):
                geom.copy()
        with monkeypatch.context() as m:
            m.setitem(copyreg.dispatch_table, SkyCoord, lambda x: (str, ("replacement",)))
            assert geom.copy().region.center == "replacement"
        with monkeypatch.context() as m:
            m.setitem(copy._deepcopy_dispatch, SkyCoord, lambda x, memo: 123)
            assert geom.copy().region.center == 123
        assert not calls
        with rt.accelerate_gammapy_regions():
            geom.copy()
        assert hits(calls) == 1
    assert "_init_copy" not in vars(RegionGeom)


def test_failure_during_copy_and_cleanup():
    class Refuses:
        def __deepcopy__(self, memo):
            raise RuntimeError("cannot clone")

    obj = circle()
    obj.meta["tag"] = Refuses()
    source = geometry(obj)
    for enabled in (False, True):
        with pytest.raises(RuntimeError, match="cannot clone"):
            run(source, enabled)
        assert "_init_copy" not in vars(RegionGeom)


@pytest.mark.parametrize("n", [12, 36, 41, 49])
def test_background_circle_counts_and_distant_shared_nodes(n):
    region = first = circle()
    for i in range(1, n):
        region = region | (first if i == n - 1 else circle())
    source = geometry(region)
    expected, w1, _ = run(source, False)
    result, w2, calls = run(source, True)
    assert w1 == w2
    assert hits(calls) == 1
    assert pickle.dumps(result.region) == pickle.dumps(expected.region)
    child = result.region
    while type(child) is CompoundSkyRegion:
        child = child.region1
    assert child is result.region.region2 and child is not first


def test_inconsistent_private_type_table_declines_atom():
    region = circle()
    kinds = list(impl._KINDS)
    kinds[5] = (region,)
    assert impl._NATIVE(region, tuple(kinds)) is None


def test_all_ordered_binary_list_graphs_through_four_nodes():
    """Compare both the value and the alias relation at every edge."""
    from itertools import product

    root = circle()
    total = 0
    for size in range(1, 5):
        edges = [list(product(range(i + 1), repeat=2)) for i in range(size)]
        for choices in product(*edges):
            # All lists are reachable through the tag. Edge 0 denotes an
            # immutable sentinel, i+1 denotes a previously allocated list.
            nodes = [None]
            for a, b in choices:
                nodes.append([nodes[a], nodes[b]])
            root.meta["tag"] = nodes
            reference = copy.deepcopy(root)
            candidate = impl._NATIVE(root, impl._KINDS)
            assert candidate is not None
            copies = candidate.meta["tag"]
            assert copies is not nodes and len(copies) == len(nodes)
            assert pickle.dumps(reference) == pickle.dumps(candidate)
            assert len({id(x) for x in nodes[1:] + copies[1:]}) == 2 * size
            for i, (a, b) in enumerate(choices, 1):
                assert copies[i][0] is copies[a] and copies[i][1] is copies[b]
            total += 1
    assert total == 617


def test_bad_copy_signature_and_nested_overrides_restore():
    geom = geometry(circle())
    old = RegionGeom._init_copy
    for enabled in (False, True):
        with rt.capture_dispatch() as calls:
            with pytest.raises(TypeError, match="unexpected keyword"):
                with rt.accelerate_gammapy_regions() if enabled else nullcontext():
                    geom.copy(no_such_parameter=1)
            assert hits(calls) == int(enabled)
        assert RegionGeom._init_copy is old and "_init_copy" not in vars(RegionGeom)
    try:
        with rt.accelerate_gammapy_regions():

            def override(self):
                return self

            RegionGeom._init_copy = override
        assert RegionGeom._init_copy is override
    finally:
        if "_init_copy" in vars(RegionGeom):
            del RegionGeom._init_copy
