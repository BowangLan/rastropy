"""Differential contracts for frame metadata and copied WCS pipelines."""

import copy
import copyreg
import pickle
import warnings
from abc import ABCMeta
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS, Galactic, SkyCoord
from astropy.nddata import Cutout2D
from astropy.utils.masked import Masked
from astropy.wcs import WCS, Sip

import rastropy as r
import rastropy._frame_copy as bridge
from rastropy.wcs import WCS as Local

pytestmark = pytest.mark.skipif(not bridge._SUPPORTED, reason="requires the audited copy protocol")


def fast(info, memo):
    return bridge._NATIVE(info, memo, ABCMeta, u.Unit, u.CompositeUnit)


def meta(rows=2, width=3, *, aliases=False):
    keys = [ABCMeta(f"Repr{x}", (), {}) for x in range(rows)]
    names = ["l"] * width
    data = {
        k: {"names": names if aliases else names.copy(), "units": (u.deg, None, u.km / u.s)}
        for k in keys
    }
    if aliases and len(keys) > 2:
        data[keys[-1]] = data[keys[0]]
    return data


def bookkeeping(memo):
    return (
        [(None if k == id(memo) else k, type(v)) for k, v in memo.items()],
        [id(x) for x in memo.get(id(memo), [])],
    )


@pytest.mark.parametrize("rows", [0, 1, 2, 3, 63, 64, 65])
@pytest.mark.parametrize("width", [0, 1, 16, 17])
@pytest.mark.parametrize("aliases", [True, False])
@pytest.mark.parametrize("keep", [True, False])
def test_bounded_graph(rows, width, aliases, keep):
    info = meta(rows, width, aliases=aliases)
    left, right = {}, {}
    if keep:
        left[id(left)] = [info]
        right[id(right)] = [info]
    before = bookkeeping(right)
    out = fast(info, right)
    if not (1 <= rows <= 64 and width <= 16):
        assert out is None and before == bookkeeping(right)
        return
    ref = copy.deepcopy(info, left)
    assert out == ref and list(ref) == list(out)
    assert bookkeeping(left) == bookkeeping(right)
    for cls in out:
        row = info[cls]
        assert out[cls] is right[id(row)] and out[cls] is not row
        assert tuple(row) == tuple(out[cls])
        assert (
            out[cls]["names"] is right[id(row["names"])] and out[cls]["names"] is not row["names"]
        )
        assert out[cls]["units"] is ref[cls]["units"] is row["units"]


@pytest.mark.parametrize(
    "bad",
    [
        "extra",
        "missing",
        "nonclass",
        "otherclass",
        "leaf",
        "sequence",
        "key",
        "row",
        "keep",
        "shared",
        "huge",
        "nonint",
        "subclass",
        "recursion",
    ],
)
def test_refusal_has_no_writes(bad):
    class Custom(dict):
        pass

    info = meta()
    key = list(info)[-1]
    row = info[key]
    memo = {}
    if bad == "extra":
        row["x"] = ()
    elif bad == "missing":
        del row["names"]
    elif bad in ("nonclass", "otherclass"):
        info[object if bad == "otherclass" else 1] = row
    elif bad == "leaf":
        row["names"].append(1)
    elif bad == "sequence":
        row["units"] = {}
    elif bad == "key":
        row["name"] = row.pop("names")
    elif bad == "row":
        info[key] = Custom(row)
    elif bad == "keep":
        memo[id(memo)] = ()
    elif bad == "shared":
        memo[id(memo)] = row["names"]
    elif bad == "huge":
        memo = dict.fromkeys(range(4097))
    elif bad == "nonint":
        memo["key"] = 0
    elif bad == "subclass":
        memo = Custom()
    else:
        row["names"].append(row["names"])
    before = bookkeeping(memo)
    assert fast(info, memo) is None and bookkeeping(memo) == before


@pytest.mark.parametrize("idx", range(9))
def test_seeded_memo(idx):
    x = ICRS()
    info = meta()
    vars(x)["representation_info"] = info
    key = list(info)[-1]
    row = info[key]
    member = [
        info,
        key,
        row,
        next(iter(row)),
        row["names"],
        row["units"],
        u.deg,
        None,
        row["names"][0],
    ][idx]
    sentinel = object()
    left, right = [{id(member): sentinel} for _ in range(2)]
    assert fast(info, right) is None and right == left
    ref = copy.deepcopy(x, left)
    with r.capture_dispatch() as calls, r.accelerate_frame_copies():
        out = copy.deepcopy(x, right)
    assert not calls and bookkeeping(left) == bookkeeping(right)
    assert vars(ref)["representation_info"] == vars(out)["representation_info"]


@pytest.mark.parametrize("cls", [ICRS, Galactic])
@pytest.mark.parametrize("data", ["empty", "scalar", "array", "masked", "cartesian", "sky"])
def test_frames(cls, data):
    lat = np.linspace(-80, 90, 16) * u.deg
    if data == "empty":
        x = cls()
    elif data == "cartesian":
        x = cls([1, 2] * u.pc, [0, 1] * u.pc, [0, 1] * u.pc, representation_type="cartesian")
    elif data == "scalar":
        x = cls(1 * u.deg, 2 * u.deg)
    else:
        if data == "masked":
            lat = Masked(lat, mask=np.arange(lat.size) % 2 == 0)
        x = cls(lat, lat)
    y = cls()
    vars(y)["representation_info"] = vars(x)["representation_info"]
    root = SkyCoord(x, copy=False) if data == "sky" else x
    graph = [root, y, x, y, root]
    graph.append(graph)
    left, right = {}, {}
    ref = copy.deepcopy(graph, left)
    with r.accelerate_frame_copies(), r.capture_dispatch() as calls:
        out = copy.deepcopy(graph, right)
    assert out[-1] is out and out[0] is out[4] and out[1] is out[3] and out[2] is not x
    assert calls["coordinates.deepcopy", "rust", cls.__name__] >= 1
    if data == "sky":
        # set.__reduce__ creates a fresh list for SkyCoord's empty attribute
        # set. Require exactly this temporary in the same two memo positions.
        def normalized(one, other):
            (temporary,) = one.keys() - other.keys() - {id(one)}
            assert type(one[temporary]) is list and one[temporary] == []
            assert any(id(item) == temporary and item == [] for item in one[id(one)])
            entries, kept = bookkeeping(one)
            return (
                [(0 if k == temporary else k, t) for k, t in entries],
                [0 if k == temporary else k for k in kept],
            )

        assert normalized(left, right) == normalized(right, left)
    else:
        assert bookkeeping(left) == bookkeeping(right)
    assert repr(out[0]) == repr(ref[0])
    assert vars(out[1])["representation_info"] is vars(out[2])["representation_info"]
    assert vars(out[1])["representation_info"] is not vars(x)["representation_info"]
    if x.has_data:
        for name in x.data.components:
            actual = getattr(out[2].data, name)
            np.testing.assert_equal(actual.value, getattr(ref[2].data, name).value)
            assert not np.shares_memory(actual, getattr(x.data, name))
        np.testing.assert_equal(out[2].mask, ref[2].mask)


def sky(cls, kind="icrs", hot=True):
    x = cls(naxis=3 if kind == "cube" else 2, preserve_units=True)
    ctype = ["GLON-CAR", "GLAT-CAR"] if kind == "gal" else ["RA---TAN", "DEC--TAN"]
    x.wcs.ctype = ctype + (["FREQ"] if x.naxis == 3 else [])
    x.wcs.crpix = np.arange(x.naxis) * 6 + 3.5
    x.wcs.set()
    x.pixel_shape = (20,) * x.naxis
    x.pixel_bounds = [(1, 16)] * x.naxis
    if hot:
        x.world_axis_object_classes
    return x


@pytest.mark.parametrize("cls,scope", [(Local, True), (Local, False), (WCS, True)])
@pytest.mark.parametrize("kind", ["icrs", "gal", "cube", "default"])
@pytest.mark.parametrize("hot", [False, True])
def test_wcs_state(cls, scope, kind, hot):
    x = sky(cls, kind, hot) if kind != "default" else cls()
    x.other = {"a": x._naxis, "b": x.wcs, "list": [1, 2]}
    left, right = {}, {}
    with r.use_backend("astropy"):
        ref = copy.deepcopy(x, left)
    with r.accelerate_frame_copies() if scope else nullcontext(), r.capture_dispatch() as calls:
        out = copy.deepcopy(x, right)
    assert calls["wcs.deepcopy", "python", "direct initialization"] == 1
    if hot and kind != "default":
        assert calls["coordinates.deepcopy", "rust", "Galactic" if kind == "gal" else "ICRS"] == 1
    assert bookkeeping(left) == bookkeeping(right)
    assert type(out) is type(ref) is cls and list(vars(out)) == list(vars(ref))
    assert out.wcs is not x.wcs and out.other["b"] is out.wcs
    assert out.other["a"] is out._naxis and out._naxis is not x._naxis
    assert out.pixel_bounds == ref.pixel_bounds and out.pixel_shape == ref.pixel_shape
    assert out._init_kwargs == ref._init_kwargs
    assert out.to_header_string() == ref.to_header_string()
    coords = np.arange(3 * x.naxis, dtype=float).reshape((3, x.naxis))
    np.testing.assert_equal(out.all_pix2world(coords, 0), ref.all_pix2world(coords, 0))
    assert out.deepcopy().to_header_string() == ref.to_header_string()
    if not hot:
        for obj in (ref, out):
            with pytest.raises(TypeError, match="cannot pickle 'astropy.wcs.Wcsprm' object"):
                pickle.dumps(obj)
            del obj.other["b"]
        assert (
            pickle.loads(pickle.dumps(out)).to_header_string()
            == pickle.loads(pickle.dumps(ref)).to_header_string()
        )
    if hot and kind != "default":
        frame = out.world_axis_object_classes["celestial"][2]["frame"]
        source = x.world_axis_object_classes["celestial"][2]["frame"]
        assert frame is not source and repr(frame) == repr(source)
        assert frame.representation_info is not source.representation_info
    out.wcs.crpix[0] += 4
    out.other["list"].append(3)
    assert out.wcs.crpix[0] != x.wcs.crpix[0] and x.other["list"] == [1, 2]


@pytest.mark.parametrize("mode", ["trim", "strict", "partial"])
@pytest.mark.parametrize("pos", [(9, 11), (0, 19), (170, 10)])
def test_cutout(mode, pos):
    x = sky(WCS)
    a = np.arange(400).reshape((20, 20))

    def run():
        try:
            c = Cutout2D(a, pos, (5, 7), wcs=x, mode=mode, fill_value=-1)
        except ValueError as exc:
            return type(exc), str(exc)
        return (
            c.data.tobytes(),
            c.data.strides,
            np.shares_memory(a, c.data),
            c.wcs.to_header_string(),
            c.slices_original,
            c.slices_cutout,
            c.origin_original,
            c.wcs.array_shape,
        )

    expected = run()
    with r.accelerate_frame_copies():
        assert run() == expected


def test_warning_registry():
    x = sky(WCS)

    def observed():
        with warnings.catch_warnings(record=True) as log:
            warnings.simplefilter("default")
            for i in range(2):
                warnings.warn("same location", UserWarning, stacklevel=1)
                if not i:
                    x.deepcopy()
        return [(item.category, str(item.message), item.lineno) for item in log]

    expected = observed()
    with r.accelerate_frame_copies():
        assert len(expected) == 2 and observed() == expected


@pytest.mark.parametrize(
    "case",
    ["subclass", "sip", "patched", "ctor", "fix", "state", "memo", "disabled", "force", "registry"],
)
def test_wcs_fallback(monkeypatch, case):
    class Child(WCS):
        pass

    x = sky(Child if case == "subclass" else WCS, hot=False)
    memo = {}
    if case == "sip":
        a = np.zeros((3, 3))
        x.sip = Sip(a, a, None, None, x.wcs.crpix)
    elif case == "patched":
        monkeypatch.setattr(WCS, "__deepcopy__", lambda s, m: s)
    elif case in ("ctor", "fix"):
        name = "__init__" if case == "ctor" else "fix"
        original = getattr(WCS, name)

        def wrapper(self, *args, **kwargs):
            return original(self, *args, **kwargs)

        monkeypatch.setattr(WCS, name, wrapper)
    elif case == "state":
        del x._pixel_bounds
    elif case == "memo":
        memo = type("Memo", (dict,), {})()
    elif case == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    elif case == "registry":
        monkeypatch.setitem(copy._deepcopy_dispatch, Galactic, lambda x, m: x)
    expected = copy.deepcopy(x)
    with (
        r.accelerate_frame_copies(),
        r.capture_dispatch() as calls,
        r.use_backend("astropy" if case == "force" else "auto"),
    ):
        out = copy.deepcopy(x, memo)
    assert not calls
    assert type(out) is type(expected) and (out is x) == (expected is x)
    assert list(vars(out)) == list(vars(expected))
    assert out.to_header(relax=True).tostring() == expected.to_header(relax=True).tostring()


@pytest.mark.parametrize(
    "case",
    [
        "reducer",
        "custom",
        "deep",
        "basic",
        "none",
        "unit",
        "unit_instance",
        "error",
        "state",
        "memo",
    ],
)
def test_copy_protocol(monkeypatch, case):
    x = ICRS()
    info = meta()
    vars(x)["representation_info"] = info
    memo = dict
    if case == "reducer":
        monkeypatch.setitem(copyreg.dispatch_table, ICRS, lambda x: (str, ("custom",)))
    elif case == "custom":
        monkeypatch.setattr(ICRS, "__reduce_ex__", lambda x, v: "global")
    elif case == "deep":
        monkeypatch.setattr(ICRS, "__deepcopy__", lambda x, m: ("custom", len(m)), raising=False)
    elif case in ("basic", "none"):
        monkeypatch.setattr(ICRS, "__reduce_ex__", None)
        monkeypatch.setattr(
            ICRS, "__reduce__", (lambda s: (str, ("fallback",))) if case == "basic" else None
        )
    elif case == "unit":
        monkeypatch.setattr(u.Unit, "__deepcopy__", lambda x, m: "unit")
    elif case == "unit_instance":
        monkeypatch.setattr(u.deg, "__deepcopy__", lambda m: "private")
    elif case == "error":

        def fail(self, protocol):
            raise ValueError("failure", protocol)

        monkeypatch.setattr(ICRS, "__reduce_ex__", fail)
    elif case == "state":

        class Bad:
            def __deepcopy__(self, m):
                raise RuntimeError("deep")

        info[list(info)[0]]["names"].append(Bad())
    else:
        memo = type("Memo", (dict,), {})

    def run():
        m = memo()
        try:
            result = copy.deepcopy(x, m)
        except (ValueError, RuntimeError, copy.Error) as e:
            return type(e), e.args, bookkeeping(m)
        return (
            result is x,
            vars(result)["representation_info"] if isinstance(result, ICRS) else result,
            bookkeeping(m),
        )

    expected = run()
    with r.accelerate_frame_copies(), r.capture_dispatch() as calls:
        assert run() == expected and not calls


def test_scope_ownership():
    x = sky(WCS)
    original = WCS.__deepcopy__

    def run():
        with r.capture_dispatch() as counts:
            x.deepcopy()
            copy.deepcopy(ICRS())
        return sum(counts.values())

    def nested():
        with r.accelerate_frame_copies():
            return run()

    with pytest.raises(ArithmeticError), r.accelerate_frame_copies():
        assert nested() == 3
        assert Context().run(run) == 0
        saved = copy_context()
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(nested).result() == 0
            assert pool.submit(saved.run, run).result() == 0
        raise ArithmeticError
    assert WCS.__deepcopy__ is original and saved.run(run) == 0
    assert not any(c in copy._deepcopy_dispatch for c in (ICRS, Galactic))
    with r.accelerate_frame_copies():
        assert saved.run(run) == 0 and run() == 3
    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(nested).result() == 0


def test_scope_preserves_replacements():
    def replacement(x, m):
        return x

    original = WCS.__deepcopy__
    try:
        with r.accelerate_frame_copies():
            copy._deepcopy_dispatch[ICRS] = replacement
            WCS.__deepcopy__ = replacement
        assert copy._deepcopy_dispatch[ICRS] is WCS.__deepcopy__ is replacement
        x = Local()
        assert copy.deepcopy(x) is x
    finally:
        copy._deepcopy_dispatch.pop(ICRS, None)
        WCS.__deepcopy__ = original
