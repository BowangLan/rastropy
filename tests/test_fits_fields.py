"""Differential sequence, state, observation and error checks on real fits.Card."""

import itertools
import struct
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import astropy
import numpy as np
import pytest
from astropy.config import configuration
from astropy.io import fits
from astropy.io.fits import Card

import rastropy as rt
from rastropy import _fits_fields as impl

SUPPORTED = sys.version_info[:2] == (3, 12) and astropy.__version__ == "7.2.4"
NATIVE = (impl._OP, "rust", "scalar fields")
CACHED = (impl._OP, "python", "cached fields")


@pytest.fixture(autouse=True)
def config():
    # On a first ever access Astropy must initialize the settings itself.
    with (
        fits.conf.set_temp("strip_header_whitespace", True),
        fits.conf.set_temp("enable_record_valued_keyword_cards", True),
    ):
        yield


def freeze(v):
    if isinstance(v, tuple):
        return tuple(map(freeze, v))
    if isinstance(v, float):
        return (type(v), struct.pack(">d", v))
    return type(v), v


def state(c):
    return [(k, freeze(v)) for k, v in vars(c).items()]


def run(image, indices, enabled, pre=()):
    observations = []
    with (
        warnings.catch_warnings(record=True) as w,
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_cards() if enabled else nullcontext(),
    ):
        warnings.simplefilter("always")
        c = Card.fromstring(image)
        for name in pre:
            getattr(c, name)
        observations.append(state(c))
        for i in indices:
            try:
                value = freeze(tuple(c) if i is tuple else c[i])
            except Exception as e:
                value = type(e), str(e)
            observations.append((value, state(c)))
        observations.append([(s.category, str(s.message)) for s in w])
    return observations, calls


INDICES = (tuple, 0, 1, 2, 3, -1, -3, -4, slice(None), slice(2, 0, -1), 1 << 70, "bad", 0.5)


@pytest.mark.parametrize("strip", [False, True])
@pytest.mark.parametrize("pre", [(), ("keyword",), ("comment",), ("value",), ("value", "comment")])
def test_partial_state_and_index_protocol(strip, pre):
    for text in (
        "-0.0",
        "0012",
        "-123456789012345678901234567890",
        "+00.001D-2",
        "1E+999",
        "-.9e-999",
        "-0D00",
        "3.",
        "1.5d0",
        "T",
        "F",
        "'x / y   '",
        "''",
        "'        '",
    ):
        image = ("OBJECT  =   " + text + "    /   a / b ").ljust(80)
        with fits.conf.set_temp("strip_header_whitespace", strip):
            expected, _ = run(image, INDICES, False, pre)
            actual, calls = run(image, INDICES, True, pre)
        assert actual == expected
        assert calls[NATIVE] == int(SUPPORTED and len(pre) < 2)
        assert bool(calls[CACHED]) == SUPPORTED


@pytest.mark.parametrize("first", [3, -7, slice(0, 2), slice(0, 1, 0), [], {}, None, 1.1, 1 << 70])
def test_first_index_failure_also_populates_all_fields(first):
    image = "GAIN    = 1.0D-04 / e- per ADU".ljust(80)
    expected, _ = run(image, [first, tuple], False)
    actual, calls = run(image, [first, tuple], True)
    assert actual == expected
    assert calls[NATIVE] == int(SUPPORTED)


@pytest.mark.parametrize(
    "text",
    [
        "DP1     = 'AXIS.1: 2.0'",
        "HISTORY details",
        "COMMENT comment",
        "END",
        "  ",
        "HIERARCH instrument width = 14",
        "badkey  = 2",
        "B       = (1.0,2.0)",
        "A       = / undefined",
        "A       = *bad* / broken",
        "C       = 'a''b' / quote",
        "A       = 1 E 3",
        "TRASH",
        "A       = 'front&'".ljust(80) + "CONTINUE  'back'",
    ],
)
def test_delegate_nonstandard_cards(text):
    image = text.ljust(80)
    expected, _ = run(image, INDICES, False)
    actual, calls = run(image, INDICES, True)
    assert actual == expected
    assert not calls[NATIVE]


def test_config_and_card_edits_between_indices():
    def observe(enabled):
        c = Card.fromstring("OBJECT  = 'x     ' / test".ljust(80))
        changes = []
        with rt.accelerate_fits_cards() if enabled else nullcontext():
            it = iter(c)
            changes.append(next(it))
            with fits.conf.set_temp("strip_header_whitespace", False):
                changes.append(next(it))
                c.comment = "replaced  "
                changes.append(next(it))
                c.value = "edited   "
                changes.append(tuple(c))
            changes.append((tuple(c), c.image, state(c)))
            h = fits.Header([c])
            changes.append(h.tostring())
        return changes

    assert observe(True) == observe(False)


def test_callback_sees_populated_state_and_can_edit():
    def test(enabled):
        c = Card.fromstring("NAME    = 'before' / hello".ljust(80))
        before = []

        class Index:
            def __index__(self):
                before.append(state(c))
                c.value = "after"
                return 1

        with rt.accelerate_fits_cards() if enabled else nullcontext():
            return c[Index()], before, tuple(c), state(c)

    assert test(True) == test(False)


def test_alias_missing_or_invalid_settings(monkeypatch):
    s = configuration.get_config("astropy.io.fits")
    image = "SCALE   = 1234 / ok".ljust(80)
    for key, value in (
        ("enabled_record_valued_keyword_cards", False),
        ("strip_header_whitespace", "malformed"),
        ("enable_record_valued_keyword_cards", "yes"),
    ):
        with monkeypatch.context() as m:
            m.setitem(s, key, value)
            actual, calls = run(image, [1], True)
            assert actual == run(image, [1], False)[0]
            assert not calls[NATIVE]
    for key in ("strip_header_whitespace", "enable_record_valued_keyword_cards"):
        with monkeypatch.context() as m:
            m.delitem(s, key)
            actual, calls = run(image, [1], True)
            assert s[key] is True and not calls[NATIVE]
            assert actual == run(image, [1], False)[0]


def test_boundaries_and_context_restoration(monkeypatch):
    saved = Card.__getitem__

    class Child(Card):
        pass

    def one(cls=Card):
        with rt.capture_dispatch() as calls:
            assert tuple(cls.fromstring("X       = 12 / abc".ljust(80))) == ("X", 12, "abc")
        return calls

    with pytest.raises(RuntimeError, match="stop"):
        with rt.accelerate_fits_cards(), rt.accelerate_fits_cards():
            assert one()[NATIVE] == int(SUPPORTED)
            assert not one(Child)
            with rt.use_backend("astropy"):
                assert not one()
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert not one()
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(one).result()
            raise RuntimeError("stop")
    assert Card.__getitem__ is saved
    with monkeypatch.context() as m:
        m.setattr(Card, "_parse_value", lambda self: 79)
        with rt.accelerate_fits_cards():
            assert Card.fromstring("X       = 12".ljust(80))[1] == 79


def test_exhaustive_short_tokens_match_supported_grammar():
    # Every admitted short token must agree, including the cached value spelling.
    count = 0
    for size in range(5):
        for parts in itertools.product("0.+-eD' /TF", repeat=size):
            image = ("A       = " + "".join(parts) + "   / c").ljust(80)
            if impl._SCAN(image.encode()) is None:
                continue
            count += 1
            expected, _ = run(image, [1], False)
            actual, calls = run(image, [1], True)
            assert expected == actual, image
            assert calls[NATIVE] == int(SUPPORTED)
    assert count > 100


def test_fits_table_file_and_repeated_access(tmp_path):
    src = tmp_path / "sample.fits"
    t = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="TIME", format="D", unit="s", array=np.arange(4096.0)),
            fits.Column(name="FLUX", format="E", array=np.linspace(-1, 1, 4096)),
        ]
    )
    t.header["OBJECT"] = ("target  ", "a / b")
    t.header["TEMP"] = (-0.0, "early")
    t.header["HISTORY"] = "calibration"
    t.writeto(src, checksum=True)

    def read(enabled):
        from astropy.table import Table

        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_fits(),
            rt.accelerate_fits_cards() if enabled else nullcontext(),
        ):
            with fits.open(src, checksum=True) as f:
                result = Table.read(f[1])
                cards = f[1].header.cards
                return (
                    result.meta,
                    result.as_array().tobytes(),
                    [state(c) for c in cards],
                    [tuple(c) for c in cards],
                    f[1].header.tostring(),
                ), calls

    got, calls = read(True)
    assert got == read(False)[0]
    assert bool(calls[NATIVE]) == SUPPORTED
