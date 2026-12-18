"""Public SkyCoord differential checks, parser state and native pair boundaries."""

import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context
from fractions import Fraction

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS, Angle, SkyCoord
from astropy.coordinates import sky_coordinate_parsers as parsers
from astropy.table import Column

import rastropy
from rastropy import _angle_scope as angles
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local

UNITS = (u.hourangle, u.deg)
ROUTE = ("coordinates.SkyCoord.__init__", "rust", "ICRS sexagesimal pairs")
DECIMAL = (*ROUTE[:2], "ICRS decimal degrees")
SAMPLE = [
    "J000000-000000",
    "J235959.99+900000.00",
    "01:12:30.456 -07:22:02",
    "03 43 01.002 +07 58 42.074693",
    "J000006.53+003055.2",
]


def component(x):
    layers = []
    while isinstance(x, np.ndarray):
        layers.append(
            (
                type(x),
                x.dtype.str,
                x.shape,
                x.strides,
                x.flags.num,
                id(getattr(x, "unit", None)),
                tuple(vars(x)) if hasattr(x, "__dict__") else (),
                np.asarray(x).tobytes(),
            )
        )
        x = x.base
    return layers


def state(x):
    frame = x.frame
    lon, lat = frame.data.lon, frame.data.lat
    return (
        tuple(vars(x)),
        x._extra_frameattr_names,
        tuple(vars(frame)),
        type(frame),
        type(frame.data),
        tuple(vars(frame.data)),
        tuple(frame.data.differentials),
        frame.representation_type,
        frame.differential_type,
        frame.shape,
        tuple((key, tuple(values)) for key, values in frame.cache.items()),
        component(lon),
        component(lon.wrap_angle),
        component(lat),
    )


def observe(cls, seq, kw):
    angles._NORMALIZER.cache_clear()
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            obj = cls(seq, **kw)
        except Exception as exc:
            result = (type(exc), str(exc), type(exc.__cause__), str(exc.__cause__))
        else:
            assert type(obj) is cls
            result = state(obj)
        cache = angles._NORMALIZER.cache_info()
        lexer = getattr(angles._THREAD_LOCAL, "_lexer", None)
        saved = None if lexer is None else (lexer.lexdata, lexer.lexpos, lexer.lexlen)
    return result, [(w.category, str(w.message)) for w in log], cache, saved


def compare(data, kw, scoped, expected=True, route=ROUTE):
    before = Angle.__new__, SkyCoord.__init__
    truth = observe(SkyCoord, data, kw)
    original = data.copy() if isinstance(data, np.ndarray) else list(data)
    with rastropy.accelerate_angle_parsing() if scoped else nullcontext() as owner:
        with rastropy.capture_dispatch() as calls:
            actual = observe(SkyCoord if scoped else Local, data, kw)
        if owner is not None:
            assert owner.snapshot()["counts"]["coordinate_batches"] == int(expected)
    assert actual == truth
    assert calls[route] == int(expected)
    assert calls[DECIMAL if route == ROUTE else ROUTE] == 0
    assert before == (Angle.__new__, SkyCoord.__init__)
    if isinstance(data, np.ndarray):
        np.testing.assert_array_equal(data, original)
    else:
        assert all(x is y for x, y in zip(data, original, strict=True))


@pytest.mark.parametrize("scoped", [False, True])
@pytest.mark.parametrize("kind", ["tuple", "list", "array", "readonly"])
@pytest.mark.parametrize("unit", [UNITS, "hourangle, deg", ["hourangle", "deg"], u.deg, "deg"])
def test_construction(kind, unit, scoped):
    values = SAMPLE * 52
    if unit is u.deg or unit == "deg":
        values[1] = "J3595959.99-900000.0"
    if kind == "tuple":
        values = tuple(values)
    if kind in ("array", "readonly"):
        values = np.array(values, dtype="U32")
        values.flags.writeable = kind != "readonly"
    compare(values, dict(unit=unit, frame="icrs"), scoped)


@pytest.mark.parametrize("at", [0, 143, 255])
@pytest.mark.parametrize(
    "bad",
    [
        "J240000+123456",
        "J236000+000000",
        "J120000+000060",
        "J120000-900001",
        "01:02:03 +12:34:60",
        "J000000+000000\x00",
        "01:02:03 04:05:06:07",
        "J120000.00+123456.003",
        "J120000−123456",
        "-1 1 1 2 2 2",
    ],
)
def test_whole_fallback_warnings_errors_and_cache(at, bad):
    data = [SAMPLE[-1]] * 256
    data[at] = bad
    compare(data, {"unit": UNITS}, at == 143, False)


@pytest.mark.parametrize(
    "case",
    [
        "short",
        "strided",
        "object",
        "metadata",
        "copy",
        "frame",
        "alias",
        "incompatible",
        "subclass",
        "profile",
        "owner",
        "mixed",
        "bad_unit",
        "bad_signature",
        "class",
    ],
)
def test_declines(case, monkeypatch):
    seq = np.full(256, SAMPLE[-1], dtype="U24")
    kw = {"unit": UNITS}
    if case == "short":
        seq = seq[:-1]
    if case == "strided":
        seq = seq[::-1]
    if case == "object":
        seq = seq.astype(object)
    if case == "metadata":
        seq = seq.view(np.dtype("U24", metadata={"id": 42}))
    if case == "copy":
        kw["copy"] = False
    if case == "frame":
        kw["frame"] = "fk5"
    if case == "alias":
        kw["unit"] = (u.hour, u.deg)
    if case == "incompatible":
        kw["unit"] = (u.m, u.m)
    if case == "subclass":
        seq = Column(seq, name="sky")
    if case == "profile":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "True")
    if case == "owner":
        monkeypatch.setattr(parsers, "_parse_one_coord_str", lambda x, **kw: ("1", "2"))
    if case == "mixed":
        seq = [SAMPLE[-1]] * 255 + [(1.0, 2.0)]
    if case == "bad_unit":
        kw["unit"] = ("rad", "m", "m", "m")
    if case == "bad_signature":
        kw["nonsense"] = 1
    if case == "class":
        kw["frame"] = ICRS()
    compare(seq, kw, False, False)


def test_cache_disable_context_and_restoration():
    data = SAMPLE * 52
    cls = SkyCoord
    before = SkyCoord.__init__
    with pytest.raises(ValueError, match="injected"):
        with rastropy.accelerate_angle_parsing() as scope:
            assert cls is SkyCoord and cls.__init__ is not before
            with rastropy.use_backend("astropy"):
                cls(data, unit=UNITS)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(cls, data, unit=UNITS).result()
            Context().run(cls, data, unit=UNITS)
            assert scope.counts["coordinate_batches"] == 0
            cls(data, unit=UNITS)
            assert scope.counts["coordinate_batches"] == 1
            raise ValueError("injected")
    assert scope.restored and cls.__init__ is before


def test_foreign_slot_preserved():
    before = SkyCoord.__init__

    def other(*args, **kw):
        return before(*args, **kw)

    try:
        with pytest.raises(angles.ScopeError, match="SkyCoord"):
            with rastropy.accelerate_angle_parsing():
                SkyCoord.__init__ = other
        assert SkyCoord.__init__ is other
    finally:
        SkyCoord.__init__ = before


def test_mutation_and_pickle():
    data = SAMPLE * 52
    x = Local(data, unit=UNITS)
    y = SkyCoord(data, unit=UNITS)
    assert np.signbit(x.frame.data.lat.value[0])
    for v in (x, y):
        v[1] = v[0]
        assert not np.shares_memory(v.copy().frame.data.lon, v.frame.data.lon)
        assert type(pickle.loads(pickle.dumps(v))) is type(v)
    assert state(x) == state(y)

    def rendered(value):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = value.to_string("hmsdms")
        return out, [(w.category, str(w.message)) for w in caught]

    assert rendered(x) == rendered(y)


def test_private_bounds_and_all_or_none():
    parse = _native.skycoord_sexagesimal_components
    words = np.array(SAMPLE, dtype="U32").view(np.uint32).reshape(len(SAMPLE), 32)
    a, b = parse(words, True)
    assert a[1].tolist() == [0, 23, 1, 3, 0]
    assert b[0].tolist() == [1, 0, 1, 0, 0]
    words[-1, -1] = 1
    assert parse(words, True) is None
    assert a[1][-1] == 0 and not np.shares_memory(words, a[1])
    assert parse(np.empty((1, 33), dtype=np.uint32), True) is None
    with pytest.raises(ValueError):
        parse(words[:, ::-1], True)
    with pytest.raises(ValueError):
        parse(words, 1)


@pytest.mark.parametrize("scoped", [False, True])
@pytest.mark.parametrize("unit", ["deg", u.deg, ("deg", "deg"), [u.deg, u.deg]])
@pytest.mark.parametrize("container", ["list", "tuple", "array"])
def test_decimal_icrs_signed_zero_and_precision(unit, scoped, container):
    values = [
        "+359.999999999999 -0.0",
        "0.0 -90.000000000000",
        "000.001 +090.00",
        "00.000000000001 -00.000000000001",
        "1.234567890123 0.125",
        "12.02 -24.2876",
    ] * 43
    if container == "tuple":
        values = tuple(values)
    if container == "array":
        values = np.array(values, dtype="U32")
        values.flags.writeable = False
    compare(values, {"unit": unit, "frame": ICRS}, scoped, route=DECIMAL)


@pytest.mark.parametrize("at", [0, 121, 255])
@pytest.mark.parametrize(
    "bad",
    [
        "1.0 2.0\x00",
        "12.0 -0.2\x00x",
        "12.1  1.1",
        "−0.5 +1.1",
        "1.0 +90.000000000001",
        "12.0 -90.1",
        "360.0 0.0",
        "-0.2 0.1",
        "3.0 1.2345678901234",
        "2.0 nan",
        "00:10:01 +12:23:34",
        "2e-3 4.0",
        "1 2",
        "12.5 4.4deg",
    ],
)
def test_decimal_whole_batch_delegates(at, bad):
    values = ["12.0 30.0"] * 256
    values[at] = bad
    compare(values, {"unit": "deg"}, at == 121, False, DECIMAL)


def test_decimal_units_and_replaced_native(monkeypatch):
    values = ["12.0 -0.0"] * 256
    compare(values, {"unit": UNITS}, True, False, DECIMAL)
    with rastropy.use_backend("astropy"):
        compare(values, {"unit": "deg"}, False, False, DECIMAL)
    monkeypatch.setattr(_native, "skycoord_decimal_degrees", lambda *_: pytest.fail("called"))
    compare(values, {"unit": "deg"}, True, False, DECIMAL)


def test_decimal_native_bounds_and_fraction_oracle():
    parse = _native.skycoord_decimal_degrees
    rng = np.random.default_rng(3232026)
    rows = []
    for places in range(1, 13):
        for major, f in zip(rng.integers(360, size=1024), rng.integers(10**places, size=1024)):
            sign = "-" if places < 12 or major < 100 else ""
            rows.append(f"{major}.{f:0{places}d} {sign}{major % 90}.{f:0{places}d}")
    assert max(map(len, rows)) == 32
    compare(rows, {"unit": "deg"}, True, route=DECIMAL)
    words = np.array(rows, dtype="U32").view(np.uint32).reshape(-1, 32)
    ra, dec = parse(words)

    # Round the exact rational, restoring the sign that Fraction erases on zero.
    def value(text):
        magnitude = float(abs(Fraction(text)))
        return -magnitude if text.startswith("-") else magnitude

    truth = np.array([[value(t) for t in r.split()] for r in rows])
    assert ra.tobytes() == truth[:, 0].tobytes()
    assert dec.tobytes() == truth[:, 1].tobytes()
    words.fill(0)
    assert ra.tobytes() == truth[:, 0].tobytes()
    assert parse(words) is None
    assert parse(np.zeros((1_000_001, 1), np.uint32)) is None
    assert parse(np.zeros((1, 33), np.uint32)) is None
    with pytest.raises(ValueError):
        parse(words[::-1])


def test_decimal_width_and_container_boundaries():
    single = "359.999999999999 -89.999999999999"
    assert len(single) == 33
    compare([single] * 256, {"unit": "deg"}, True, False, DECIMAL)
    for length, accepted in [(255, False), (256, True)]:
        compare(["0.00 +1.0"] * length, {"unit": "deg"}, True, accepted, DECIMAL)
    compare(np.full(256, "1.2 -3.4")[::-1], {"unit": "deg"}, False, False, DECIMAL)


@pytest.mark.parametrize("container", [list, tuple])
@pytest.mark.parametrize("decimal,hour", [(True, False), (False, False), (False, True)])
def test_python_sequence_matches_padded_array_without_materialization(
    container, decimal, hour, monkeypatch
):
    from rastropy import _coordinate_text as text

    source = ["0.0 -0.0000", "+359.9 90.0", "18.5 +3.25"] if decimal else SAMPLE
    data = container(source * 126)
    words = np.asarray(data, dtype="U32").view(np.uint32).reshape(len(data), -1)
    expected = (
        _native.skycoord_decimal_degrees(words)
        if decimal
        else _native.skycoord_sexagesimal_components(words, hour)
    )
    actual = _native.skycoord_text_rows(data, decimal, hour)
    for original, current in zip(expected, actual, strict=True):
        for a, b in zip(
            (original,) if decimal else original, (current,) if decimal else current, strict=True
        ):
            assert (a.shape, a.dtype, a.tobytes()) == (b.shape, b.dtype, b.tobytes())
            assert b.flags.writeable and not np.shares_memory(a, b)
    monkeypatch.setattr(text, "_words", lambda _: pytest.fail("sequence copied to UCS-4"))
    compare(data, {"unit": UNITS if hour else "deg"}, True, route=DECIMAL if decimal else ROUTE)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "12.3 -1.2\x00",
        "12.3\x00 -1.2",
        "J123456+010203\x00",
        "12.3 −1.2",
        "a" * 33,
        "2.5 4.5é",
        "12.3 \udfff",
        "12.3 𝟡.0",
        12.5,
        None,
    ],
)
def test_sequence_preflight_leaves_objects_untouched(bad):
    import sys

    parse = _native.skycoord_text_rows
    size = sys.getsizeof(bad)
    for decimal, first in ((True, "12.3 -1.2"), (False, "J123456+010203")):
        for i in (0, 128, 255):
            values = [first] * 256
            values[i] = bad
            assert parse(values, decimal, False) is None
            assert values[i] is bad
    assert sys.getsizeof(bad) == size


def test_sequence_rejects_foreign_types_and_out_of_range_lengths():
    class Trap(str):
        def isascii(self):
            pytest.fail("inspected a subclass")

        def __len__(self):
            pytest.fail("called a subclass length")

    class OddList(list):
        def __iter__(self):
            pytest.fail("iterated a subclass")

        def __len__(self):
            pytest.fail("inspected a subclass")

    parse = _native.skycoord_text_rows
    sample = "1.0 2.0"
    rows = [sample] * 256
    for data in (
        rows[:-1],
        [sample] * 1_000_001,
        OddList(rows),
        [Trap(sample)] * 256,
        iter(rows),
        np.array(rows),
        np.arange(256),
        None,
    ):
        assert parse(data, True, False) is None
    assert parse(rows, True, True) is None
    for flags in ((1, False), (False, np.bool_(True))):
        with pytest.raises(ValueError, match="Python bool"):
            parse(rows, *flags)
    assert parse([sample] * 1_000_000, True, False)[1][-1] == 2.0


def test_sequence_binding_replaced_delegates(monkeypatch):
    monkeypatch.setattr(_native, "skycoord_text_rows", lambda *_: pytest.fail("called"))
    compare(["12.3 -1.2"] * 256, {"unit": "deg"}, True, False, DECIMAL)
    compare(SAMPLE * 52, {"unit": UNITS}, False, False)
