"""Compare constructor, Astropy helpers and NumPy dispatch down to input state."""

import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import astropy.coordinates as ac
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord as Original

import rastropy as r
import rastropy.coordinates as rc
from rastropy.coordinates import SkyCoord as Local
from rastropy.coordinates import _batch

SIZES = ("scalar", "vary", "vector", "frame", "list")
MODES = ("build", "legacy", "stack", "join")
ROUTES = dict(
    build="SkyCoord.sequence",
    legacy="concatenate",
    stack="SkyCoord.stack",
    join="SkyCoord.concatenate",
)


def make(cls, n=32, kind="scalar", frame="icrs"):
    rng = np.random.default_rng(128)
    lon = rng.uniform(0.0, 360.0, n * 5)
    lat = rng.uniform(-90.0, 90.0, n * 5)
    lon[:4] = [-0.0, 0.0, np.nextafter(360.0, 0.0), 180.0]
    lat[:4] = [0.0, -0.0, 90.0, -90.0]
    c = cls(lon, lat, unit="deg", frame=frame)
    if kind == "list":
        return [cls(x, y, unit="deg", frame=frame) for x, y in zip(lon[:n], lat[:n], strict=True)]
    if kind == "frame":
        return list(c.frame[:n])
    if kind == "scalar":
        return list(c[:n])
    if kind == "vector":
        return tuple(c[j * 5 : j * 5 + 5] for j in range(n))
    return [c[j * 5 : j * 5 + 1 + j % 5] if j % 3 else c[j * 5] for j in range(n)]


def layout(a):
    x = a
    bases = []
    while isinstance(x, np.ndarray):
        bases.append((type(x), x.shape, x.dtype, x.strides, x.flags.num))
        x = x.base
    return (bases, type(x), a.unit, a.value.tobytes())


def snapshot(obj):
    f = obj.frame if isinstance(obj, Original) else obj
    d = f.data
    return (
        tuple(vars(obj)),
        type(f),
        tuple(vars(f)),
        tuple(vars(d)),
        type(d),
        f.shape,
        tuple((k, tuple(v)) for k, v in vars(f).get("cache", {}).items() if isinstance(v, dict)),
        layout(d.lon),
        layout(d.lat),
        d.lon.wrap_angle.value,
        tuple(vars(d.lon)),
        tuple(vars(d.lat)),
    )


def call(mode, items, cls, kw=None):
    fn = {
        "build": cls,
        "legacy": rc.concatenate if cls is Local else ac.concatenate,
        "join": np.concatenate,
        "stack": np.stack,
    }[mode]
    return fn(items, **(kw or {}))


def observe(fn):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            y = fn()
            error = None
        except Exception as exc:
            y = None
            error = (type(exc), str(exc))
    return y, error, [(m.category, str(m.message)) for m in caught]


def paired(mode, make_items, scoped=False, kw=None, native=True):
    a, b = make_items(Original), make_items(Original if scoped else Local)
    expected, err, notes = observe(lambda: call(mode, a, Original, kw))
    with r.capture_dispatch() as log, r.accelerate_coordinates() if scoped else nullcontext():
        actual, error, warns = observe(lambda: call(mode, b, Original if scoped else Local, kw))
    assert (error, warns) == (err, notes)
    assert log[("coordinates." + ROUTES[mode], "rust", "homogeneous directions")] == int(native)
    if error:
        return
    assert type(actual) is (Original if scoped or mode == "legacy" else Local)
    assert actual.representation_type is expected.representation_type
    assert snapshot(actual) == snapshot(expected)
    assert [snapshot(z) for z in a] == [snapshot(z) for z in b]
    for src in (b[0], b[-1]):
        data = src.frame.data if isinstance(src, Original) else src.data
        assert not np.shares_memory(data.lon, actual.data.lon)
        assert not np.shares_memory(data.lat, actual.data.lat)
    text, exc, notes = observe(actual.to_string)
    ref, reference_error, refnotes = observe(expected.to_string)
    assert (exc, notes) == (reference_error, refnotes)
    assert np.array_equal(text, ref)
    restored = pickle.loads(pickle.dumps(actual))
    assert restored.data.lon.value.tobytes() == expected.data.lon.value.tobytes()
    initial = b[0].data.lon.value.tobytes()
    actual.data.lon.view(np.ndarray).flat[0] = 25.0
    assert b[0].data.lon.value.tobytes() == initial


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("kind", SIZES)
@pytest.mark.parametrize("mode,scoped", [("build", False), ("build", True), ("legacy", False)])
def test_batches(mode, scoped, kind, frame):
    paired(mode, lambda cls: make(cls, kind=kind, frame=frame), scoped)


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize(
    "mode,kind", [("stack", "scalar"), ("stack", "vector"), ("stack", "list"), ("join", "vector")]
)
@pytest.mark.parametrize("scoped", [False, True])
def test_numpy(mode, kind, frame, scoped):
    def inputs(cls):
        batch = make(cls, kind=kind, frame=frame)
        batch[0].data.lon.view(np.ndarray).flat[0] = 0.0
        return batch

    paired(mode, inputs, scoped, kw={"axis": 0})


@pytest.mark.parametrize("n", [1, 31, 32, 33, 257])
def test_threshold_and_repeated_object(n):
    paired("build", lambda cls: make(cls, 1) * n, native=n >= 32)


@pytest.mark.parametrize("mode", ["build", "stack", "legacy"])
@pytest.mark.parametrize(
    "problem",
    [
        "mixed",
        "nonfinite",
        "hour",
        "extra",
        "wrap",
        "float32",
        "wrong",
        "subclass",
        "motion",
        "cache",
        "meta",
        "empty",
        "mutated",
        "info",
        "distance",
        "hook",
    ],
)
def test_whole_batch_delegation(problem, mode):
    def inputs(cls):
        v = make(cls)

        class Sub(cls):
            pass

        j = -1
        if problem == "mixed":
            v[j] = cls(12, 23, unit="deg", frame="galactic")
        if problem == "wrong":
            v[j] = "malformed"
        if problem == "subclass":
            v[j] = Sub(1, 2, unit="deg")
        if problem == "hour":
            v[j] = cls(4, 2, unit=(u.hourangle, u.deg))
        if problem == "motion":
            v[j] = cls(3, 4, pm_ra_cosdec=1 * u.mas / u.yr, pm_dec=2 * u.mas / u.yr, unit="deg")
        if problem == "distance":
            v[j] = cls(3 * u.deg, 4 * u.deg, distance=3 * u.pc)
        if problem == "extra":
            v[j] = cls(1, 3, unit="deg", obstime="J2000")
        if problem == "float32":
            v[j] = cls(np.float32(4), np.float32(3), unit="deg")
        if problem == "wrap":
            v[j].data.lon.wrap_angle = 180 * u.deg
        if problem == "nonfinite":
            v[j].data.lon.view(np.ndarray)[...] = np.nan
        if problem == "mutated":
            v[j].data.lat.view(np.ndarray)[...] = 91.0
        if problem == "info":
            v[j].info.name = "tag"
        if problem == "meta":
            v[j].data.lon.info.name = "value"
        if problem == "hook":
            v[j].custom = True
        if problem == "cache":
            v[j].frame.tag = 0
        if problem == "empty":
            v[j] = cls([], [], unit="deg")
        return v

    a, b = inputs(Original), inputs(Original)
    target = Local if mode == "legacy" else Original
    ref, err, w = observe(lambda: call(mode, a, Original))
    with r.accelerate_coordinates(), r.capture_dispatch() as dispatch:
        actual, e, ws = observe(lambda: call(mode, b, target))
    assert not any(k[1] == "rust" for k in dispatch)
    assert (e, ws) == (err, w)
    if err is None:
        assert type(ref) is type(actual)
        assert actual.shape == ref.shape
        for k in ("lon", "lat"):
            assert layout(getattr(actual.data, k)) == layout(getattr(ref.data, k))
    assert ["info" in vars(o) for o in a if isinstance(o, Original)] == [
        "info" in vars(o) for o in b if isinstance(o, Original)
    ]


def test_scope_nested_threads_contexts_and_foreign_replacement(monkeypatch):
    seq = make(Original)
    seq[0].data.lon.view(np.ndarray)[...] = 0.0
    saved = Original.__init__, Original.__array_function__

    def run():
        with r.capture_dispatch() as seen:
            assert type(Original(seq)) is Original
            assert type(np.stack(seq)) is Original
        return sum(n for (_, backend, _), n in seen.items() if backend == "rust")

    with pytest.raises(KeyError), r.accelerate_coordinates():
        with r.accelerate_coordinates():
            assert run() == 2
            context = copy_context()
            assert Context().run(run) == 0
            with r.use_backend("astropy"):
                assert run() == 0
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(context.run, run).result() == 0
                with pytest.raises(RuntimeError, match="main thread"):
                    pool.submit(r.accelerate_coordinates().__enter__).result()
        raise KeyError
    assert (Original.__init__, Original.__array_function__) == saved
    assert "__array_function__" not in vars(Original)
    with r.accelerate_coordinates():
        assert context.run(run) == 0
    with monkeypatch.context() as patch:
        patch.setattr(Original, "__init__", saved[0])

        def foreign(*args):
            raise AssertionError()

        with r.accelerate_coordinates():
            patch.setattr(Original, "__init__", foreign)
        assert Original.__init__ is foreign
        with pytest.raises(RuntimeError, match="replaced"), r.accelerate_coordinates():
            pass


def test_descriptor_warnings_before_info_and_deep_route():
    from astropy.utils.exceptions import AstropyPendingDeprecationWarning

    from rastropy.coordinates.funcs import concatenate

    assert concatenate is rc.concatenate
    items = make(Original)
    with warnings.catch_warnings():
        warnings.simplefilter("error", AstropyPendingDeprecationWarning)
        with pytest.raises(AstropyPendingDeprecationWarning):
            concatenate(items)
    assert not any("info" in vars(x) for x in items)


def test_explicit_options_indices_and_disabled(monkeypatch):
    seq = make(Local, kind="vector")
    with r.capture_dispatch() as setup:
        out = Local(np.zeros(160), np.zeros(160), unit="deg")
    assert setup[("coordinates.SkyCoord.columns", "rust", "canonical degrees")] == 1
    with r.capture_dispatch() as log:
        Local(seq, copy=False)
        np.stack(seq, axis=-1)
        assert np.concatenate(seq, out=out) is out
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        Local(seq)
        np.stack(seq)
    assert not any(k[1] == "rust" for k in log)


def test_native_validation():
    seq = make(Original)
    seq[0].data.lon.view(np.ndarray)[...] = 0.0
    types = _batch._contract(Original, ac.ICRS)
    assert r._native.sky_collect(seq, types, 1) is None
    assert r._native.sky_collect(seq, types, 3) is None
    assert r._native.sky_collect(seq, (), 0) is None
    assert r._native.sky_collect(seq + [object()], types, 0) is None
    for item in seq:
        item.data.lon.flags.writeable = False
    assert r._native.sky_collect(seq, types, 0) is not None
    a = seq[-1].data.lon
    bad = np.ndarray((), dtype="f8", buffer=bytearray(9), offset=1).view(type(a))
    vars(bad).update(vars(a))
    seq[-1].data._lon = bad
    assert r._native.sky_collect(seq, types, 0) is None


@pytest.mark.parametrize("fn", [np.stack, np.concatenate])
def test_longitude_signed_zero_preserves_reference_route(fn):
    data = make(Local, kind="vector")
    assert np.signbit(data[0].data.lon.value[0])
    with r.capture_dispatch() as seen:
        result = fn(data)
    assert result.data.lon.value.flat[0] == 0
    assert not seen


def test_callback_drift_and_ambient_policy(monkeypatch):
    seq = make(Original, kind="vector")
    original = Original.is_equivalent_frame
    calls = []

    def hooked(self, other):
        calls.append(other)
        return original(self, other)

    with monkeypatch.context() as m:
        m.setattr(Original, "is_equivalent_frame", hooked)
        with r.accelerate_coordinates(), r.capture_dispatch() as log:
            Original(seq)
            assert not log
    assert len(calls) == len(seq) - 1
    with r.accelerate_coordinates(), r.capture_dispatch() as log, np.errstate(invalid="raise"):
        Original(seq)
        assert not log


def test_coordinate_scope_restores_before_delegate(monkeypatch):
    original = Original.__init__

    def foreign(*args):
        raise RuntimeError()

    with monkeypatch.context() as m:
        m.setattr(Original, "__array_function__", foreign)
        with pytest.raises(RuntimeError, match="replaced"), r.accelerate_coordinates():
            pass
        assert Original.__init__ is original


def test_mutation_no_reuse_and_no_info_loss():
    seq = make(Original)
    with r.accelerate_coordinates(), r.capture_dispatch() as log:
        a = Original(seq)
        initialized = [item.info for item in seq]
        seq[1].data.lon.view(np.ndarray)[...] = 15.5
        b = Original(seq)
        assert b.data.lon.value[1] == 15.5
        assert a.data.lon.value[1] == 0.0
        assert all(item.info is before for item, before in zip(seq, initialized, strict=True))
        assert log[("coordinates.SkyCoord.sequence", "rust", "homogeneous directions")] == 2
