"""Test the MJD fast paths at both public entry points and at the NumPy boundary."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import astropy
import erfa
import numpy as np
import pytest
from astropy.time import Time, conf, formats
from astropy.time.utils import day_frac
from astropy.utils import iers

import rastropy as r
from rastropy import _native
from rastropy.time import Time as Local

N = 4096
pytestmark = pytest.mark.skipif(
    sys.version_info[:2] != (3, 12)
    or astropy.__version__ != "7.2.4"
    or np.__version__ != "2.5.5"
    or erfa.__version__ != "2.0.1.5"
    or erfa.version.erfa_version != "2.0.1"
    or not _native.short_stack_fp_supported(),
    reason="outside the numerical contract",
)


@pytest.fixture(autouse=True)
def offline():
    with iers.conf.set_temp("auto_download", False):
        yield


def image(a):
    raw = a.tobytes()
    if (
        a.dtype == np.longdouble
        and a.itemsize == 16
        and np.finfo(a.dtype).nmant == 63
        and sys.byteorder == "little"
    ):
        # Only the delegated long-double subformat has x87 padding.
        # All 80 bits of every value participate, including the sign.
        raw = np.frombuffer(raw, "u1").reshape(-1, 16)[:, :10].tobytes()
    return (
        type(a),
        type(a.base),
        a.dtype,
        a.shape,
        a.strides,
        a.flags.num,
        raw,
        np.asarray(getattr(a, "mask", False)).tobytes(),
    )


def outcome(f):
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            result = f()
        except Exception as err:
            result = (type(err), str(err))
        return result, [(x.category, str(x.message), x.filename, x.lineno) for x in messages]


def diff(cls, fn):
    reference = outcome(lambda: fn(Time))
    with (
        r.capture_dispatch() as counts,
        r.accelerate_time_scales() if cls is Time else nullcontext(),
    ):
        trial = outcome(lambda: fn(cls))
    assert trial == reference
    return trial[0], counts


def words():
    integers = np.array([1, 2, 3, 40000, 57753, 57754, 65535, 65536, 2**29, 2**30 - 1], float)
    base = np.r_[integers, integers + 0.5, 2**30]
    x = np.r_[base, np.nextafter(base, np.inf), np.nextafter(base, -np.inf)]
    return x[(x >= 1) & (x <= 2**30)]


@pytest.mark.parametrize("offset", range(30))
def test_rounding_at_powers_and_uniform_significands(offset):
    rng = np.random.default_rng(offset + 313)
    bits = rng.integers(0, 1 << 52, size=8193, dtype=np.uint64) | np.uint64((1023 + offset) << 52)
    a = bits.view("f8")
    a[: len(words())] = words()
    a.flags.writeable = False
    x, y = day_frac(a, 0.0)
    expected = day_frac(x + 2400000.5, y)
    before = image(a)
    got = _native.mjd_parts(a)
    assert tuple(map(image, got)) == tuple(map(image, expected))
    assert not np.shares_memory(got[0], got[1])
    assert image(_native.mjd_values(*got)) == image(a.copy())
    assert image(a) == before


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize("shape", [(N,), (16, 256), (2, 2, 2, 2, 2, 129)])
@pytest.mark.parametrize("name", ["mjd", "jd", "unix", "gps", "isot"])
@pytest.mark.parametrize("selector", ["*", "float", None])
def test_cache_words_mutation_and_shared_replicas(cls, shape, name, selector):
    a = np.resize([57753.0, 57754.0, 59000.125, 56300.5, 56100.75], shape)

    def pair(klass):
        t = klass(a, format="mjd", scale="tt")
        t.format = name
        x = t.to_value("mjd", selector)
        state = (
            image(t._time.jd1),
            image(t._time.jd2),
            image(x),
            tuple(t.cache["format"]),
            "_id_cache" in vars(t),
        )
        assert x is t.to_value("mjd", selector)
        x.flat[2] = 100.0
        assert t.to_value("mjd", selector).flat[2] == 100.0
        assert not np.shares_memory(x, t._time.jd1) and not np.shares_memory(x, t._time.jd2)
        # Astropy 7.2.4 links a view's caches. A replica of an owning
        # array shares its dates, yet retains independent cache entries.
        replica = t.replicate()
        replica[(0,) * len(shape)] = t.reshape(-1)[1]
        assert t.to_value("mjd", selector) is x and x.flat[0] == a.flat[0]
        assert t._time.jd2.flat[0] == replica._time.jd2.flat[0]
        linked = t[:]
        linked[(0,) * len(shape)] = t.reshape(-1)[1]
        assert not t.cache["format"]
        y = t.mjd
        assert y is t.mjd and x is not y
        assert y.flat[2] != 100.0 and y.flat[0] == a.flat[1]
        return state, image(y), tuple(t.cache["format"]), image(linked.mjd)

    value, calls = diff(cls, pair)
    assert len(value) == 4
    # An ISOT replica on Local has its own private subclass and delegates.
    expected = 0 if cls is Local and name == "isot" else 3
    assert calls["time.output", "rust", "mjd"] == expected
    assert calls["time.input", "rust", "mjd"] == 1


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize(
    "case",
    [
        "short",
        "masked",
        "view",
        "long",
        "decimal",
        "bad",
        "bad_type",
        "subclass",
        "custom",
        "override",
        "numeric",
        "foreign",
        "strict",
        "disabled",
        "worker",
        "given",
        "readonly",
        "config",
        "str",
        "tiny",
    ],
)
def test_declines_and_cache_keys(cls, case, monkeypatch):
    class Derived(cls):
        pass

    if case == "custom":

        class Replacement(formats.TimeMJD):
            def to_value(self, **kwargs):
                raise RuntimeError("custom mjd")

        monkeypatch.setitem(Time.FORMATS, "mjd", Replacement)
    if case == "override":
        monkeypatch.setattr(
            formats.TimeMJD, "to_value", lambda self, **kw: np.full(self.jd1.shape, 17.0)
        )
    if case == "numeric":

        def fail(*args, **kw):
            raise RuntimeError("external numeric")

        monkeypatch.setattr(formats.TimeNumeric, "to_value", fail)
    if case == "foreign":
        monkeypatch.setattr(_native, "mjd_values", lambda *_: pytest.fail("unexpected entry"))

    a = np.linspace(57750, 57755, N)
    if case == "masked":
        a = np.ma.array(a, mask=np.arange(N) % 27 == 0)
    if case == "short":
        a = a[:-1]
    selector = {
        "long": "long",
        "decimal": "decimal",
        "bad": "unknown",
        "bad_type": 3,
        "str": "str",
    }.get(case)

    def exercise(klass):
        t = (Derived if case == "subclass" else klass)(a, format="mjd", scale="tt")
        if case == "view":
            t = t[::-1]
        if case == "given":
            t.out_subfmt = "long"
        if case == "tiny":
            t._time.jd2[-1] = 1e-90
        if case == "readonly":
            t.writeable = False

        def convert():
            x = t.to_value("mjd", selector)
            val = x.tolist() if x.dtype.hasobject else image(x)
            return val, tuple(t.cache["format"]), image(t._time.jd2)

        if case == "worker":
            with ThreadPoolExecutor(1) as pool:
                return pool.submit(copy_context().run, convert).result()
        if case == "strict":
            with np.errstate(all="raise"):
                return convert()
        if case == "disabled":
            with r.use_backend("astropy"):
                return convert()
        if case == "config":
            with conf.set_temp("masked_array_type", "numpy"):
                old = t.mjd
            with conf.set_temp("masked_array_type", "astropy"):
                assert t.mjd is not old
                return convert()
        return convert()

    value, counts = diff(cls, exercise)
    if case == "custom":
        assert value == (RuntimeError, "custom mjd")
    elif case == "numeric":
        assert value == (RuntimeError, "external numeric")
    elif case in ("bad", "bad_type"):
        assert value[0] in (ValueError, TypeError)
    else:
        assert len(value) == 3
    assert counts["time.output", "rust", "mjd"] == {"readonly": 1, "config": 2}.get(case, 0)


@pytest.mark.parametrize(
    "bad",
    [0.0, -1.0, np.nextafter(1.0, 0.0), np.nextafter(2.0**30, np.inf), np.inf, np.nan, 1e75, 1e-85],
)
def test_nonadmission_at_last_element(bad):
    a = np.full(N, 55124.0)
    a[-1] = bad
    assert _native.mjd_parts(a) is None
    if not np.isfinite(bad) or abs(bad) > 2.0**43 or 0 < abs(bad) < 2.0**-200:
        assert _native.mjd_values(a, np.zeros_like(a)) is None

    def make(cls):
        t = cls(a, format="mjd", scale="tt")
        return image(t._time.jd1), image(t._time.jd2), image(t.mjd)

    value, _ = diff(Local, make)
    assert len(value) == (3 if np.isfinite(bad) else 2)


def test_index_collisions_last_slot_and_label_errors():
    n = 65536
    slots = np.random.default_rng(252).permutation(np.tile(np.arange(n), 4))
    a = np.full(len(slots), 2451545.0)
    b = (slots - 32768) * 2.0**-16
    first, labels = _native.exposure_index(a, b)
    assert labels.dtype == np.uint16 and labels.max() == 65535 and first.size == n
    compact = [a[first], b[first], np.linspace(-1e-3, 1e-3, n)]
    for x in [labels, *compact]:
        x.flags.writeable = False
    inverse = labels.reshape(64, 64, 64)
    output = _native.exposure_values(inverse, *compact)
    for x, y in zip(output, compact, strict=True):
        assert image(x) == image(y.take(inverse))
        assert not np.shares_memory(x, y)
    assert output[1].ravel().tobytes() == b.tobytes()
    with pytest.raises(ValueError, match="index"):
        _native.exposure_values(np.array([0, n - 1], dtype="u2"), *[x[:-1] for x in compact])
    with pytest.raises(ValueError, match="dimensions"):
        _native.exposure_values(inverse, compact[0], compact[1], compact[2][:-1])
    assert _native.exposure_index(np.zeros(N), np.zeros(N)) is None
    with pytest.raises(ValueError, match="aligned"):
        _native.mjd_parts(a[::-1])
    with pytest.raises(ValueError, match="matching"):
        _native.mjd_values(a, b[:-1])


def test_scope_ownership_and_replacement(monkeypatch):
    before = Time.to_value, Time._get_time_fmt
    with pytest.raises(RuntimeError, match="intentional"), r.accelerate_time_scales():
        with r.accelerate_time_scales():
            assert Time.to_value is not before[0] and Time._get_time_fmt is not before[1]
        raise RuntimeError("intentional")
    assert (Time.to_value, Time._get_time_fmt) == before
    with monkeypatch.context() as patch:

        def external(*args):
            return "replacement"

        patch.setattr(Time, "to_value", external)
        with r.accelerate_time_scales():
            assert Time.to_value is external

    def third_party(*args):
        return 17

    try:
        with r.accelerate_time_scales():
            Time.to_value = third_party
            Time._get_time_fmt = third_party
        assert Time.to_value is third_party and Time._get_time_fmt is third_party
    finally:
        del Time.to_value
        del Time._get_time_fmt
    assert (Time.to_value, Time._get_time_fmt) == before
