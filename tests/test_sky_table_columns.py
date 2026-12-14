"""Degree column comparisons with an independent copy of each input."""

import pickle
import warnings
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS, Angle, Galactic, SkyCoord
from astropy.table import Column, MaskedColumn, Table

import rastropy
from rastropy.coordinates import SkyCoord as Local

TABLE = ("coordinates.SkyCoord.table", "rust", "degree columns")
NUMERIC = ("coordinates.SkyCoord.columns", "rust", "canonical degrees")
NORMALIZE = Angle._convert_unit_to_angle_unit
DTYPES = ("<f4", ">f4", "<f8", ">f8")


def _array(a):
    return (
        type(a),
        a.dtype.str,
        a.strides,
        a.shape,
        a.flags.num,
        a.base is None,
        np.asarray(a).tobytes(),
    )


def _input(a):
    if type(a) is np.ndarray:
        return _array(a)
    attrs = vars(a)
    return (
        _array(a),
        tuple(attrs),
        a.name,
        a.unit,
        a.description,
        a.format,
        repr(attrs.get("_meta")),
        repr(attrs["info"]._attrs) if "info" in attrs else None,
        len(a.indices),
    )


def _component(a):
    state = vars(a)
    info = None
    if "info" in state:
        i = a.info
        assert i._parent is a
        info = (type(i), tuple(i._attrs), repr(i._attrs), i.name, i.description, i.format, i.unit)
    return (_array(a), tuple(state), a.unit, info)


def _object(x):
    f = x.frame
    data = x.data
    assert f.cache["representation"][("UnitSphericalRepresentation", False)] is data
    return (
        tuple(vars(x)),
        type(f),
        tuple(vars(f)),
        tuple(f.cache),
        tuple(f.cache["representation"]),
        tuple(vars(data)),
        type(data),
        x.shape,
        x.isscalar,
        x.masked,
        _component(data.lon),
        _component(data.lat),
        data.lon.wrap_angle.degree,
    )


def inputs(dtype, style):
    t = np.dtype(dtype).type
    a = np.linspace(0, 359, 33, dtype=dtype)
    b = np.linspace(-90, 90, 33, dtype=dtype)
    a[:4] = (-0.0, 0.0, np.nextafter(t(0), t(1)), np.nextafter(t(360), t(0)))
    b[:4] = (-90.0, 90.0, -0.0, 0.0)
    if style == "record":
        block = np.zeros(len(a), [("time", ">f8"), ("x", dtype), ("y", dtype), ("id", ">i8")])
        block["x"], block["y"] = a, b
        a, b = block["x"], block["y"]
    if style == "matrix":
        a, b = a.reshape(3, 11), b.reshape(3, 11)
    unit = None if style == "unitless" else u.deg
    x, y = (Column(v, unit=unit, name=k, copy=False) for k, v in (("RA", a), ("DEC", b)))
    if style in ("table", "record"):
        tab = Table([x, y], copy=False)
        return tab["RA"], tab["DEC"], tab
    if style == "metadata":
        for c in (x, y):
            c.info.description = "Measured position"
            c.info.format = "%.7f"
            c.info.meta["origin"] = {"release": [1, 2.5, "imaging"]}
    elif style == "only_lon":
        x.info
    elif style == "readonly":
        x.flags.writeable = y.flags.writeable = False
    return x, y, None


def compare(factory, route, frame=ICRS, named=False, unit="deg", local=False):
    original = (SkyCoord.__init__, SkyCoord.__array_function__)
    records = []
    for fast in (False, True):
        x, y, parent = factory()
        kw = {"frame": frame}
        if unit is not None:
            kw["unit"] = unit
        if named:
            kw.update(dict(ra=x, dec=y) if frame is ICRS else dict(l=x, b=y))
            args = ()
        else:
            args = (x, y)
        before = (_input(x), _input(y))
        NORMALIZE.cache_clear()
        cls = Local if fast and local else SkyCoord
        with (
            rastropy.accelerate_coordinates() if fast and not local else nullcontext(),
            rastropy.capture_dispatch() as dispatch,
            warnings.catch_warnings(record=True) as w,
        ):
            warnings.simplefilter("always")
            try:
                sky = cls(*args, **kw)
            except Exception as exc:
                sky = None
                error = (type(exc), str(exc))
            else:
                error = None
        stats = NORMALIZE.cache_info()
        assert dispatch == ({route: 1} if fast and route else {})
        assert original == (SkyCoord.__init__, SkyCoord.__array_function__)
        if parent is not None:
            assert x.parent_table is parent and y.parent_table is parent
        after = (_input(x), _input(y))
        if route:
            assert before == after and error is None
        if sky is not None:
            assert type(sky) is cls
            for arr in (sky.data.lon, sky.data.lat):
                assert not np.shares_memory(arr, x) and not np.shares_memory(arr, y)
        records.append(
            (
                stats,
                error,
                [(v.category, str(v.message)) for v in w],
                before,
                after,
                _object(sky) if sky is not None else None,
            )
        )
    assert records[0] == records[1]


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize(
    "style", ["lazy", "only_lon", "metadata", "readonly", "record", "table", "matrix", "unitless"]
)
@pytest.mark.parametrize("frame,named", [(ICRS, False), ("galactic", True)])
@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize("implicit", [False, True])
def test_column_forms(dtype, style, frame, named, local, implicit):
    if style == "unitless" and implicit:
        compare(lambda: inputs(dtype, style), None, frame, named, None, local)
    else:
        compare(
            lambda: inputs(dtype, style),
            TABLE,
            frame,
            named,
            None if implicit else ("deg", u.deg),
            local,
        )


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("style", ["array", "newbyteorder", "matrix"])
def test_plain_byte_order(dtype, style):
    def make():
        x, y, _ = inputs(dtype, style)
        if style == "newbyteorder":
            return (
                x.view(np.ndarray).astype(x.dtype.newbyteorder("=")),
                y.view(np.ndarray).astype(y.dtype.newbyteorder("=")),
                None,
            )
        return x.view(np.ndarray), y.view(np.ndarray), None

    compare(make, NUMERIC)


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize(
    "reason",
    [
        "invalid",
        "wrap",
        "negative",
        "nan",
        "infinite",
        "mixed",
        "stride",
        "unit",
        "index",
        "mask",
        "metadata",
        "descriptor",
        "hook",
        "mismatch",
        "empty",
    ],
)
def test_delegate(dtype, reason):
    def make():
        x, y, t = inputs(dtype, "table")
        if reason == "invalid":
            y[-1] = np.nextafter(y.dtype.type(90), y.dtype.type(100))
        if reason == "wrap":
            x[1] = 360
        if reason == "negative":
            x[-1] = -0.01
        if reason == "nan":
            x[0] = np.nan
        if reason == "infinite":
            y[0] = np.inf
        if reason == "mixed":
            y = y.astype(y.dtype.newbyteorder())
            t = None
        if reason == "stride":
            x, y, t = x[::-1], y[::-1], None
        if reason == "unit":
            x.unit = u.rad
        if reason == "index":
            t.add_index("RA")
        if reason == "mask":
            y = MaskedColumn(y, mask=np.arange(33) == 2)
            t = None
        if reason == "metadata":
            y.meta["nested"] = [[[[[2]]]]]
        if reason == "descriptor":
            x = x.view(np.dtype(x.dtype, metadata={"origin": "test"}))
            t = None
        if reason == "hook":
            x.new_attribute = True
        if reason == "mismatch":
            y, t = y[:-1], None
        if reason == "empty":
            x, y, t = x[:0], y[:0], None
        return x, y, t

    compare(make, None)


@pytest.mark.parametrize("dtype", DTYPES)
def test_state_after_mutation(dtype):
    a, b, _ = inputs(dtype, "metadata")
    with rastropy.accelerate_coordinates(), rastropy.capture_dispatch() as calls:
        first = SkyCoord(a, b)
        a[2] = 12.0
        a.info.meta["origin"]["release"].append("new")
        second = SkyCoord(a, b)
        b[-1] = 91.0
        with pytest.raises(ValueError, match="Latitude angle"):
            SkyCoord(a, b)
    assert calls == {TABLE: 2}
    assert first.data.lon[2].degree != 12.0 and second.data.lon[2].degree == 12.0
    first.data.lat[0] = 10 * u.deg
    assert b[0] == -90.0 and second.data.lat[0].degree == -90.0
    assert len(first.data.lon.info.meta["origin"]["release"]) == 3
    assert len(second.data.lon.info.meta["origin"]["release"]) == 4
    restored = pickle.loads(pickle.dumps(first))
    assert restored.data.lon.info.meta == first.data.lon.info.meta
    assert np.array_equal(restored.data.lat.value, first.data.lat.value)


@pytest.mark.parametrize("kind", ["f4", "f8"])
@pytest.mark.parametrize("swap", [False, True])
def test_word_validator(kind, swap):
    dt = np.dtype(kind)
    words = np.dtype("u" + kind[-1])
    if swap:
        dt = dt.newbyteorder()
    x = np.zeros(513, dtype=dt)
    y = x.copy()
    x[::8] = -0.0
    y[::2] = -90.0
    y[1::2] = 90.0
    check = rastropy._native.sky_degree_words
    a, b = x.view(words), y.view(words)
    assert check(a, b, swap) and check(a[::2], b[::2], swap)
    for i in (0, 1, 7, 8, 32, 128, 512):
        for value in (360.0, -1.0, np.inf, np.nan):
            x[i] = value
            assert not check(a, b, swap)
        x[i] = -0.0
    assert not check(a, b[:-1], swap)
    assert not check(a[::-1], b[::-1], swap)
    assert not check(a[:0], b[:0], swap)
    assert not check(a.view(dt), b, swap)
    assert not check(a.reshape(3, 3, 57), b.reshape(3, 3, 57), swap)
    invalid = np.zeros(260, dtype="u1")
    bad = np.ndarray((5,), buffer=invalid, dtype=words, strides=(words.itemsize + 1,))
    assert not check(bad, b[:5], swap)


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("frame", [ICRS, Galactic])
@pytest.mark.parametrize("use_guess", [True, False])
def test_empty_frame_binding(dtype, frame, use_guess):
    seen = []
    for fast in (False, True):
        x, y, t = inputs(dtype, "record")
        if frame is Galactic:
            t.rename_columns(["RA", "DEC"], ["l", "b"])
        empty = frame()
        before = dict(vars(empty))
        NORMALIZE.cache_clear()
        with (
            rastropy.accelerate_coordinates() if fast else nullcontext(),
            rastropy.capture_dispatch() as routes,
        ):
            if use_guess:
                obj = SkyCoord.guess_from_table(
                    t, **({"frame": "galactic"} if frame is Galactic else {})
                )
            else:
                obj = SkyCoord(x, y, frame=empty)
        assert routes == ({TABLE: 1} if fast else {})
        assert vars(empty) == before
        assert obj.frame is not empty
        seen.append((NORMALIZE.cache_info(), _object(obj)))
    assert seen[0] == seen[1]


@pytest.mark.parametrize("mode", ["ambiguous", "clash", "cartesian", "with_data", "disable"])
def test_guess_and_frame_fallback(mode):
    results = []
    for fast in (False, True):
        x, y, t = inputs(">f4", "record")
        if mode == "ambiguous":
            t["RA_epoch"] = x
        obj = None
        with (
            rastropy.accelerate_coordinates() if fast else nullcontext(),
            rastropy.capture_dispatch() as routes,
        ):
            try:
                if mode == "cartesian":
                    obj = SkyCoord(x, y, frame=ICRS(representation_type="cartesian"))
                elif mode == "with_data":
                    obj = SkyCoord(x, y, frame=ICRS(10 * u.deg, 12 * u.deg))
                elif mode == "disable":
                    with rastropy.use_backend("astropy"):
                        obj = SkyCoord.guess_from_table(t)
                else:
                    obj = SkyCoord.guess_from_table(t, **({"ra": x} if mode == "clash" else {}))
            except Exception as e:
                results.append((type(e), str(e)))
            else:
                results.append(_object(obj))
        assert not routes
    assert results[0] == results[1]


@pytest.mark.parametrize("kind", ["f4", "f8"])
def test_swapped_signalling_nan_and_late_failure(kind):
    dtype = np.dtype(kind).newbyteorder()
    x, y, _ = inputs(dtype, "record")
    words = np.dtype("u" + kind[-1]).newbyteorder()
    snan = 0x7F800001 if kind == "f4" else 0x7FF0000000000001

    def factory():
        a, b, t = inputs(dtype, "record")
        a.view(np.ndarray).view(words)[-1] = snan
        return a, b, t

    compare(factory, None)
    x.view(np.ndarray).view(words)[-1] = snan
    before = x.tobytes()
    check = rastropy._native.sky_degree_words
    assert not check(
        x.view(np.ndarray).view(words.newbyteorder("=")),
        y.view(np.ndarray).view(words.newbyteorder("=")),
        True,
    )
    assert x.tobytes() == before


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize(
    "kind", ["adjacent", "zero", "overlap", "singleton", "aliased", "implicit_ra"]
)
def test_strided_and_adjoining_storage(kind, dtype):
    def make():
        if kind == "zero":
            a = np.broadcast_to(np.array([30.0], dtype=dtype), (33,))
            b = np.zeros_like(a, dtype=dtype)
        else:
            data = np.arange(68, dtype=dtype)
            a, b = data[::2], data[1::2]
            if kind == "overlap":
                a, b = data[:33], data[1:34]
            if kind == "singleton":
                a, b = a[:1], b[:1]
            if kind == "implicit_ra":
                a, b = data[:33], data[1:34]
        lon = Column(a, name="ra", unit=u.deg, copy=False)
        lat = Column(b, name="dec", unit=None if kind == "implicit_ra" else u.deg, copy=False)
        return lon, lon if kind == "aliased" else lat, None

    compare(make, None if kind == "zero" else TABLE)


@pytest.mark.parametrize(
    "mode", ["unaligned", "nonmultiple", "foreign", "config", "disabled", "callback", "metadata"]
)
def test_guard_preserves_reference_side_effects(mode, monkeypatch):
    seen = []

    class Callback:
        def __deepcopy__(self, memo):
            seen.append("copy")
            return self

    outcomes = []
    for enabled in (False, True):
        a, b, _ = inputs(">f4", "table")
        if mode in ("unaligned", "nonmultiple"):
            values = np.ndarray(
                (len(a),),
                buffer=bytearray(8 * len(a)),
                offset=int(mode == "unaligned"),
                dtype=">f4",
                strides=(5 if mode == "nonmultiple" else 4,),
            )
            values[:] = np.arange(len(a))
            a = Column(values, copy=False, unit=u.deg)
        if mode == "metadata":
            a.meta["tracked"] = Callback()
        seen.clear()
        if mode == "callback":
            from rastropy.coordinates import _batch

            monkeypatch.setattr(
                rastropy._native, "sky_degree_words", lambda *args: pytest.fail("unexpected call")
            )
            assert _batch._WORDS is not rastropy._native.sky_degree_words
        if mode == "disabled":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        if mode == "foreign":

            class OtherColumn(Column):
                pass

            a = OtherColumn(a)
        with (
            np.errstate(invalid="raise") if mode == "config" else nullcontext(),
            rastropy.accelerate_coordinates() if enabled else nullcontext(),
            rastropy.capture_dispatch() as calls,
        ):
            out = SkyCoord(a, b, unit="deg")
        assert not calls
        outcomes.append((_array(out.data.lon), list(seen)))
    assert outcomes[0] == outcomes[1]


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize(
    "mode",
    ["tail_wrap", "tail_invalid", "snan", "metadata", "one_strided", "readonly", "unitless"],
)
def test_packed_finalization(dtype, mode):
    def make():
        x, y, t = inputs(dtype, "record")
        assert x.strides[0] > x.itemsize and y.strides == x.strides
        if mode == "tail_wrap":
            x[-1] = 360
        elif mode == "tail_invalid":
            y[-1] = np.nextafter(y.dtype.type(90), y.dtype.type(91))
        elif mode == "snan":
            word = dtype.replace("f", "u")
            x.view(np.ndarray).view(word)[-1] = (
                0x7F800001 if x.itemsize == 4 else 0x7FF0000000000001
            )
        elif mode == "metadata":
            y.info.description = "Measured direction"
            y.info.meta.update({"nested": {"runs": [3, 4], "area": (23.0, None)}})
            y.info.format = ".7f"
        elif mode == "one_strided":
            x, t = x.copy(), None
        elif mode == "readonly":
            x.flags.writeable = y.flags.writeable = False
        elif mode == "unitless":
            x.unit = y.unit = None
        return x, y, t

    compare(make, None if mode in ("tail_wrap", "tail_invalid", "snan") else TABLE)
