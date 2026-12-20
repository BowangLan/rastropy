"""Differential tests against Astropy's unpatched WCS and pixel-scale utility."""

import copy
import inspect
import pickle
import uuid
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from itertools import permutations

import numpy as np
import pytest
from astropy.wcs import WCS, Sip, Wcsprm, utils
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _native
from rastropy.wcs import WCS as Local
from rastropy.wcs import _axes
from rastropy.wcs import utils as local

_SELECT = WCS.celestial
_SCALES = utils.proj_plane_pixel_scales
_SKY = "wcs.WCS.celestial"
_NORM = "wcs.proj_plane_pixel_scales"
_RA = "RA---TAN"
_DEC = "DEC--TAN"
_NATIVE = _axes._NUMERIC and _native.short_stack_fp_supported()


def make(axes=(_RA, _DEC, "FREQ"), shape=True, cls=WCS, **kwargs):
    n = len(axes)
    w = cls(naxis=n, **kwargs)
    w.wcs.ctype = list(axes)
    w.wcs.cname = ["axis1", "", "axis1", "axis0", "chan"][:n]
    w.wcs.crpix = np.arange(n) + 0.5
    w.wcs.cdelt = [-0.02, 0.023, 0.125, 16.0, 7.0][:n]
    w.wcs.name = "detector view"
    w.wcs.dateobs = "2025-06-22"
    if shape:
        w.pixel_shape = [101, 79, 23, 0, 64][:n]
    return w


def bits(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()


def snapshot(w):
    # Serialize the raw public state before any conversions that may set the WCS.
    c = w.wcs
    return (
        tuple(vars(w)),
        copy.deepcopy(vars(w)),
        w.naxis,
        w.pixel_shape,
        w.array_shape,
        w.pixel_bounds,
        tuple(c.ctype),
        tuple(c.cname),
        tuple(map(str, c.cunit)),
        c.name,
        c.dateobs,
        c.alt,
        tuple(bits(getattr(c, k)) for k in ("crpix", "crval", "obsgeo", "mjdref")),
    )


def verify_pair(a, b):
    assert snapshot(a) == snapshot(b)
    assert a.to_header(relax=True).tostring() == b.to_header(relax=True).tostring()
    assert a.wcs.compare(b.wcs, 0, 0.0)
    if a.naxis:
        sample = np.linspace(-1, 3, 7 * a.naxis).reshape(7, a.naxis)
        assert bits(a.wcs_pix2world(sample.copy(), 0)) == bits(b.wcs_pix2world(sample.copy(), 0))
    if type(a) is type(b):
        assert pickle.dumps(a) == pickle.dumps(b)


def count(calls, method, backend="rust"):
    return sum(n for key, n in calls.items() if key[:2] == (method, backend))


_LAYOUTS = [
    (_RA, _DEC),
    ("GLAT-SIN", "GLON-SIN"),
    ("GLON-TAN", "GLAT-TAN", "VRAD"),
    ("X", "Y"),
    ("FREQ", "STOKES"),
    ("RA---TSC", "DEC--TSC", "CUBEFACE"),
    *permutations((_RA, _DEC, "FREQ", "TIME")),
]


@pytest.mark.parametrize("axes", _LAYOUTS)
@pytest.mark.parametrize("shape", (True, False))
@pytest.mark.parametrize("cls", (WCS, Local))
def test_selected_axes_order_flags_and_mutation(axes, shape, cls):
    original = make(axes, shape)
    source = make(axes, shape, cls)
    expected = original.celestial
    scope = rt.accelerate_wcs_axes() if cls is WCS else nullcontext()
    with scope, rt.capture_dispatch() as calls:
        result = source.celestial
        again = source.celestial
        measured = (utils if cls is WCS else local).proj_plane_pixel_scales(wcs=source)
    reference = _SCALES(original)
    assert count(calls, _SKY) == 2 * int(_axes._SUPPORTED)
    assert count(calls, _NORM) == int(_NATIVE and cls is WCS)
    assert type(result) is type(again) is cls
    assert bits(measured) == bits(reference)
    assert measured.base is reference.base is None
    verify_pair(expected, result)
    assert snapshot(original) == snapshot(source)
    assert result.wcs is not again.wcs and result.wcs is not source.wcs
    for attr in ("_init_kwargs", "_naxis"):
        assert getattr(result, attr) is not getattr(source, attr)
        assert getattr(result, attr) is not getattr(again, attr)
    measured[:] = 0
    if result.naxis:
        result.wcs.crpix[0] = -140
        result.wcs.cname[0] = "changed"
        result._naxis[0] = 130
    result._init_kwargs["keysel"] = "test"
    assert snapshot(original) == snapshot(source)
    assert snapshot(expected) == snapshot(again)


@pytest.mark.parametrize("matrix", ("cd", "pc", "crota", "signed", "arcsec"))
def test_mutable_coefficients_and_original_area_and_units(matrix):
    def sky():
        w = make((_RA, _DEC))
        if matrix in ("pc", "cd"):
            setattr(w.wcs, matrix, np.array([[0.09375, 0.076], [-0.125, 0.01234]]))
        elif matrix == "crota":
            w.wcs.crota = [0, 32.125]
        elif matrix == "signed":
            w.wcs.pc = np.array([[-0.0, 1.0], [-1.0, 0.0]])
        else:
            w.wcs.cunit = ["arcsec", "arcsec"]
        return w

    stock, current = sky(), sky()
    for i in range(3):
        scales = _SCALES(stock)
        area = utils.proj_plane_pixel_area(stock)
        quantities = stock.proj_plane_pixel_scales()
        with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
            measured = utils.proj_plane_pixel_scales(current)
            computed = utils.proj_plane_pixel_area(current)
            actual = current.proj_plane_pixel_scales()
        assert count(calls, _SKY) == int(_axes._SUPPORTED)
        assert count(calls, _NORM) == 2 * int(_NATIVE)
        assert bits(scales) == bits(measured)
        assert type(area) is type(computed) and area.tobytes() == computed.tobytes()
        for a, b in zip(quantities, actual, strict=True):
            assert type(a) is type(b) and a.unit == b.unit and bits(a.value) == bits(b.value)
        verify_pair(stock, current)
        for w in (stock, current):
            w.wcs.cname = ["axis0", str(i)]
            w.wcs.crpix[1] -= 123.5
            if matrix == "cd":
                w.wcs.cd[1, 0] += 0.2
            else:
                w.wcs.cdelt[0] *= -0.61


def observe(w, operation):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            value = operation(w)
        except Exception as exc:
            result = type(exc), exc.args, str(exc)
        else:
            if isinstance(value, WCS):
                result = snapshot(value)
            elif type(value) is np.ndarray:
                result = bits(value)
            else:
                result = type(value), value.tobytes()
        messages = [(item.category, str(item.message)) for item in log]
    return result, messages, snapshot(w)


@pytest.mark.parametrize(
    "kind",
    ("cross", "singular", "invalid", "incomplete", "incomplete-cd", "noncelestial", "cube"),
)
@pytest.mark.parametrize("op", ("select", "area", "scales"))
def test_errors_and_post_error_state(kind, op):
    def build():
        if kind == "noncelestial":
            return make(("LINEAR", "FREQ"))
        if kind == "cube":
            return make(("RA---TSC", "DEC--TSC", "CUBEFACE"))
        w = make()
        if kind == "cross":
            w.wcs.pc[0, 2] = 0.125
        if kind == "singular":
            w.wcs.pc[1, :] = 0
        if kind == "invalid":
            w.wcs.ctype = ["RA---XXX", "DEC--XXX", "FREQ"]
        if kind.startswith("incomplete"):
            w.wcs.ctype = [_RA, "LINEAR", "FREQ"]
            if kind.endswith("cd"):
                w.wcs.cd = np.diag([0.1, 0.01, 100.0])
        return w

    def operation(w):
        if op == "select":
            return w.celestial
        if op == "area":
            return utils.proj_plane_pixel_area(w)
        return utils.proj_plane_pixel_scales(w)

    a, b = build(), build()
    for _ in range(2):
        expected = observe(a, operation)
        with rt.accelerate_wcs_axes():
            actual = observe(b, operation)
        assert actual == expected


@pytest.mark.parametrize(
    "kind",
    (
        "sip",
        "preserve",
        "bounds",
        "cache",
        "extra",
        "alias",
        "subclass",
        "integer",
        "missing",
        "negative",
        "large",
        "one",
        "five",
    ),
)
def test_delegated_copies_preserve_user_state_and_custom_copiers(kind):
    class Image(WCS):
        pass

    entries = []

    class Copier:
        def __deepcopy__(self, memo):
            entries.append("copy")
            return 123

    def build():
        w = make(cls=Image if kind == "subclass" else WCS, preserve_units=kind == "preserve")
        if kind == "one":
            return make(("FREQ",))
        if kind == "five":
            return make((_RA, _DEC, "FREQ", "STOKES", "TIME"))
        if kind == "bounds":
            w.pixel_bounds = [(0, 100), (0, 78), (0, 22)]
        if kind == "sip":
            w = make((_RA, _DEC))
            a = np.zeros((3, 3))
            a[0, 2] = -1e-8
            w.sip = Sip(a, a, None, None, w.wcs.crpix)
        if kind == "extra":
            w.extra = Copier()
        if kind == "cache":
            w.world_axis_object_classes
        if kind == "alias":
            w.extra = w._init_kwargs
        if kind in ("integer", "missing", "negative", "large"):
            w._naxis[1] = dict(integer=np.int32(64), missing=None, negative=-1, large=2**68)[kind]
        return w

    a, b = build(), build()
    expected = a.celestial
    with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
        result = b.celestial
    assert count(calls, _SKY) == 0
    assert type(result) is type(expected)
    assert tuple(vars(result)) == tuple(vars(expected))
    assert result.pixel_shape == expected.pixel_shape
    assert result.pixel_bounds == expected.pixel_bounds
    assert result.to_header(relax=True).tostring() == expected.to_header(relax=True).tostring()
    if kind == "extra":
        assert result.extra == expected.extra == 123 and entries == ["copy", "copy"]
    if kind == "cache":
        assert result.world_axis_object_classes == expected.world_axis_object_classes
    if kind == "alias":
        assert result.extra is result._init_kwargs and result.extra is not b.extra
    if kind == "sip":
        assert result.sip is not b.sip and bits(result.sip.a) == bits(expected.sip.a)


def test_live_overrides_and_copy_registry(monkeypatch):
    w = make()
    original = WCS.sub
    events = []

    def sub(self, axes=None):
        events.append("sub")
        return original(self, axes)

    def copy_prm(prm, memo):
        events.append("prm")
        return prm.__deepcopy__(memo)

    def marker():
        events.append("marker")
        return uuid.UUID(int=len(events))

    with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
        with monkeypatch.context() as patch:
            patch.setattr(WCS, "sub", sub)
            assert w.celestial.naxis == 2
        with monkeypatch.context() as patch:
            patch.setitem(copy._deepcopy_dispatch, Wcsprm, copy_prm)
            assert w.celestial.naxis == 2
        with monkeypatch.context() as patch:
            patch.setattr(uuid, "uuid4", marker)
            assert w.celestial.pixel_shape == (101, 79)
        with monkeypatch.context() as patch:
            patch.setattr(WCS, "pixel_scale_matrix", property(lambda self: np.diag([3.0, 5.0])))
            assert utils.proj_plane_pixel_scales(w).tolist() == [3.0, 5.0]
    assert count(calls, _SKY) == count(calls, _NORM) == 0
    assert events == ["sub", "prm", "marker", "marker", "marker"]


def test_lifecycle_threads_and_saved_functions():
    w = make()
    expected = _SCALES(w)
    assert inspect.signature(local.proj_plane_pixel_scales) == inspect.signature(_SCALES)

    def both():
        assert w.celestial.naxis == 2
        assert bits(utils.proj_plane_pixel_scales(w)) == bits(expected)

    with rt.capture_dispatch() as calls, ThreadPoolExecutor(1) as pool:
        with pytest.raises(RuntimeError, match="unwind"), rt.accelerate_wcs_axes():
            first = WCS.celestial
            saved = utils.proj_plane_pixel_scales
            assert inspect.signature(saved) == inspect.signature(_SCALES)
            assert first.__doc__ == _SELECT.__doc__
            with rt.accelerate_wcs_axes():
                assert WCS.celestial is first
                both()
            Context().run(both)
            copied = copy_context()
            pool.submit(copied.run, both).result()
            with rt.use_backend("astropy"):
                both()
            assert bits(_SCALES(w)) == bits(expected)
            raise RuntimeError("unwind")
        assert WCS.celestial is _SELECT and utils.proj_plane_pixel_scales is _SCALES
        with rt.accelerate_wcs_axes():
            assert bits(copied.run(saved, w)) == bits(expected)
            assert copied.run(first.fget, w).naxis == 2
        assert count(calls, _SKY) == int(_axes._SUPPORTED)
        assert count(calls, _NORM) == int(_NATIVE)


def test_foreign_bindings_survive_scope_exit():
    w = make()
    try:
        with rt.accelerate_wcs_axes():
            replacement = property(lambda _: "outside")
            WCS.celestial = replacement
            utils.proj_plane_pixel_scales = int
        assert WCS.celestial is replacement and w.celestial == "outside"
        assert utils.proj_plane_pixel_scales is int
        with rt.accelerate_wcs_axes():
            assert Local().celestial == "outside" and local.proj_plane_pixel_scales(9) == 9
    finally:
        WCS.celestial = _SELECT
        utils.proj_plane_pixel_scales = _SCALES


@pytest.mark.parametrize("disabled", ("setting", "scope", "environment"))
def test_backend_switches(disabled, monkeypatch):
    w = make(cls=Local)
    if disabled == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    with (
        rt.capture_dispatch() as calls,
        rt.use_backend("astropy") if disabled == "setting" else nullcontext(),
        rt.accelerate_wcs_axes(),
        rt.use_backend("astropy") if disabled == "scope" else nullcontext(),
    ):
        assert w.celestial.naxis == 2
        assert bits(local.proj_plane_pixel_scales(w)) == bits(_SCALES(w))
        standard = make()
        assert standard.celestial.naxis == 2
        assert bits(utils.proj_plane_pixel_scales(standard)) == bits(_SCALES(standard))
    assert not any(k[1] == "rust" for k in calls)


@pytest.mark.parametrize("v", (1e-61, -1e61, 1e-201, 1e201, 1.0))
@pytest.mark.parametrize("mode", ("warn", "raise", "default"))
def test_scale_extremes_respect_numpy_errors(v, mode):
    def build():
        w = make(("X", "Y"))
        w.wcs.cdelt = [1, v]
        return w

    a, b = build(), build()
    with np.errstate(all=mode) if mode != "default" else nullcontext():
        expected = observe(a, _SCALES)
        with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
            actual = observe(b, utils.proj_plane_pixel_scales)
    assert actual == expected
    assert count(calls, _NORM) == int(_NATIVE and mode == "default" and v == 1.0)


@given(
    n=st.integers(2, 4),
    seed=st.integers(0, (1 << 64) - 1),
    zeros=st.integers(0, 16),
)
@settings(deadline=None, max_examples=300, derandomize=True)
def test_guarded_column_norms(n, seed, zeros):
    rng = np.random.default_rng(seed)
    raw = rng.uniform(0.1, 1.0, n + n * n) * 10 ** rng.uniform(-59, 60, n + n * n)
    raw *= rng.choice([-1, 1], len(raw))
    raw[rng.permutation(len(raw))[:zeros]] *= 0.0
    cdelt, pc = raw[:n], raw[n:].reshape(n, n)
    expected = np.sqrt((np.dot(np.diag(cdelt), pc) ** 2).sum(axis=0, dtype=float))
    actual = _native.wcs_pixel_scales(cdelt, pc)
    if not _native.short_stack_fp_supported():
        assert actual is None
    else:
        assert bits(actual) == bits(expected)
        assert actual.base is None and not np.shares_memory(actual, raw)


def test_private_boundary_metadata_is_not_an_array():
    with pytest.raises(TypeError):
        _native.wcs_celestial_components(np.zeros(2), None, 0)
    assert _native.wcs_celestial_components({}, None, 0) is None
    for n in (0, 1, 5, 9):
        assert _native.wcs_pixel_scales(np.ones(n), np.eye(n)) is None
    assert _native.wcs_pixel_scales(np.ones(2), np.eye(3)) is None
    for v in (np.nan, np.inf, -np.inf, 5e-324, np.nextafter(1e60, np.inf)):
        assert _native.wcs_pixel_scales(np.array([1.0, v]), np.eye(2)) is None
    if _native.short_stack_fp_supported():
        d = np.array([-1e60, 1e-60])
        p = np.diag(d)
        actual = _native.wcs_pixel_scales(d, p)
        expected = np.sqrt((np.dot(np.diag(d), p) ** 2).sum(axis=0, dtype=float))
        assert bits(actual) == bits(expected)


def test_cyclic_custom_state_uses_original_recursive_copy_failure():
    w = make()
    w.parent = w
    with pytest.raises(RecursionError):
        _ = w.celestial
    with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls, pytest.raises(RecursionError):
        _ = w.celestial
    assert not count(calls, _SKY) and w.parent is w


@pytest.mark.parametrize("value", ("string", "integer", "dictionary", "list", "tuple"))
def test_custom_objects_are_not_examined_by_native_admission(value):
    class Custom(str):
        def __eq__(self, other):
            raise AssertionError("called Python equality inside a guard")

        __hash__ = str.__hash__

    class CustomInt(int):
        def __int__(self):
            raise AssertionError("called a Python conversion inside a guard")

    class CustomDict(dict):
        def __iter__(self):
            raise AssertionError("iterated custom dict inside a guard")

    class CustomList(list):
        def __iter__(self):
            raise AssertionError("iterated custom list inside a guard")

    w = make()
    state = vars(w).copy()
    if value == "string":
        state = {Custom(k): v for k, v in state.items()}
    elif value == "integer":
        state["naxis"] = CustomInt(3)
    elif value == "dictionary":
        state["_init_kwargs"] = CustomDict(w._init_kwargs)
    elif value == "list":
        state["_naxis"] = CustomList(w._naxis)
    else:
        state["_naxis"] = tuple(w._naxis)
    assert _native.wcs_celestial_components(state, None, 0) is None


def warm(frame="FK5"):
    w = make(("GLON-SIN", "GLAT-SIN") if frame == "Galactic" else (_RA, _DEC))
    if frame != "Galactic":
        w.wcs.radesys = frame
    if frame == "FK5":
        w.wcs.equinox = 1976.5
    w.pixel_to_world(3, 5)
    return w


def frame_of(w):
    return w._components_and_classes_cache[1][1]["celestial"][2]["frame"]


@pytest.mark.parametrize("frame", ("FK5", "ICRS", "Galactic"))
def test_celestial_with_real_coordinate_cache(frame):
    source = warm(frame)
    original = frame_of(source)
    expected = source.celestial
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_axes():
        out = source.celestial
    assert count(calls, "wcs.deepcopy") == int(_axes._SUPPORTED)
    assert list(vars(out)) == list(vars(expected))
    assert out.wcs.compare(expected.wcs, 0, 0.0)
    assert out.to_header_string() == expected.to_header_string()
    assert out.pixel_shape == expected.pixel_shape
    assert out._components_and_classes_cache is not source._components_and_classes_cache
    f, g = frame_of(out), frame_of(expected)
    assert type(f) is type(original) is type(g)
    assert repr(f) == repr(g) and f is not original
    assert f.representation_info == g.representation_info
    assert f.representation_info is not original.representation_info
    if frame == "FK5":
        assert f.equinox is not original.equinox
        assert f.equinox.format == g.equinox.format
        assert f.equinox.scale == g.equinox.scale
        for attr in ("jd1", "jd2"):
            jd = getattr(f.equinox._time, attr)
            assert bits(jd) == bits(getattr(g.equinox._time, attr))
            assert not np.shares_memory(jd, getattr(original.equinox._time, attr))
    a = out.pixel_to_world(0.5, 17.5)
    b = expected.pixel_to_world(0.5, 17.5)
    for coord in ("lon", "lat"):
        observed = getattr(a.spherical, coord).degree
        expected = getattr(b.spherical, coord).degree
        assert np.isfinite(observed) and bits(observed) == bits(expected)


@pytest.mark.skipif(not _axes._SUPPORTED, reason="CPython copy protocol")
def test_fk5_state_memo_and_keepalive_order():
    from rastropy import _frame_copy, _wcs_components

    w = warm()
    f = frame_of(w)
    a, b = {}, {}
    original = copy.deepcopy(w, a)
    with rt.capture_dispatch() as calls:
        current = _frame_copy.copy_wcs(w, b, WCS, components=_wcs_components.axis_components)
    assert count(calls, "wcs.deepcopy") == 1
    assert frame_of(current).equinox == frame_of(original).equinox
    # The outer deepcopy() registers the completed WCS last.
    assert a.pop(id(w)) is original and a[id(a)].pop() is w
    assert [k if k != id(a) else None for k in a] == [k if k != id(b) else None for k in b]
    assert list(map(id, a[id(a)])) == list(map(id, b[id(b)]))
    epoch = b[id(f.equinox)]
    assert epoch is b[id(vars(f))]["_equinox"] is frame_of(current).equinox


@pytest.mark.parametrize("kind", ("second", "alias", "extra", "hook", "missing", "epoch"))
def test_foreign_fk5_state_stays_on_stock_copy(kind, monkeypatch):
    from astropy.time import Time

    w = warm()
    f = frame_of(w)
    events = []
    original = Time.__deepcopy__

    class Extra:
        def __deepcopy__(self, memo):
            events.append("extra")
            return 99

    def overridden(t, memo):
        events.append("time")
        assert id(f) in memo
        return original(t, memo)

    if kind == "alias":
        f.alias = f.equinox
    if kind == "second":
        f.other = Time("J2011")
    if kind == "extra":
        f.after_epoch = Extra()
    if kind == "hook":
        monkeypatch.setattr(Time, "__deepcopy__", overridden)
    if kind == "missing":
        del f._equinox
    if kind == "epoch":
        f.equinox.extra = 15
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_axes():
        out = w.celestial
    result = frame_of(out)
    assert not count(calls, "wcs.deepcopy")
    assert result is not f
    if kind == "alias":
        assert result.alias is result.equinox and result.equinox is not f.equinox
    if kind == "second":
        assert result.other is not f.other and result.other == f.other
    if kind == "extra":
        assert events == ["extra"] and result.after_epoch == 99
    if kind == "hook":
        assert events == ["time"]
    if kind == "missing":
        assert "_equinox" not in vars(result)


def test_reference_aliases_and_scoped_local_wcs():
    from rastropy.wcs.utils import proj_plane_pixel_scales as saved

    assert saved is _SCALES
    w = make(cls=Local)
    with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
        assert local.proj_plane_pixel_scales is utils.proj_plane_pixel_scales
        assert saved is _SCALES
        assert bits(local.proj_plane_pixel_scales(w)) == bits(saved(w))
        assert type(w.celestial) is Local
    assert count(calls, _NORM) == int(_NATIVE)
    assert count(calls, _SKY) == int(_axes._SUPPORTED)
    assert local.proj_plane_pixel_scales is utils.proj_plane_pixel_scales is saved
