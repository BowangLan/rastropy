"""FITS copies must retain card state, rebuild indices and isolate all later edits."""

import copy
import copyreg
import io
import itertools
import pickle
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import astropy
import numpy as np
import pytest
from astropy.io.fits import Card, Header
from astropy.nddata import CCDData

import rastropy as rt

SUPPORTED = sys.version_info[:2] == (3, 12) and astropy.__version__ == "7.2.4"
ROUTE = ("fits.Header.copy", "rust", "shallow cards")


def header(n=12):
    images = ["EXPTIME = 15.0 / sec", "A       = 'note   '", "HISTORY test", "A       = 8"]
    return Header.fromstring(
        "".join(s.ljust(80) for s in itertools.islice(itertools.cycle(images), n))
    )


def state(h):
    return pickle.dumps(h, protocol=5)


def inspect(h, out):
    assert type(out) is Header and out is not h
    assert type(out._keyword_indices) is type(h._keyword_indices)
    assert out._keyword_indices.default_factory is list
    assert out._rvkc_indices.default_factory is list
    assert len({id(c) for c in out.cards}) == len(out)
    assert not {id(c) for c in h.cards} & {id(c) for c in out.cards}
    return state(out), out.tostring(), list(out.items()), state(out)


@pytest.mark.parametrize("n", [0, 1, 7, 8, 9, 65, 1024])
@pytest.mark.parametrize(
    "op", [lambda h: h.copy(), copy.copy, copy.deepcopy, lambda h: h.copy(strip=True)]
)
def test_copy_variants(n, op):
    h = header(n)
    if n:
        h.cards[0].comment = "changed"
        h.cards[-1].value = "updated"
    src = state(h)
    expected = inspect(h, op(h))
    with rt.capture_dispatch() as hits, rt.accelerate_fits_header_copies():
        out = op(h)
    assert inspect(h, out) == expected
    assert state(h) == src
    assert hits[ROUTE] == int(SUPPORTED and n >= 8)


def test_each_occurrence_copied_once_shallow_and_reindexed():
    c = Card("EXPTIME", 42.0)
    c.extra = {"unit": ["seconds"]}
    h = Header([c] * 9)
    h._keyword_indices["EXPTIME"].reverse()
    h._keyword_indices["GHOST"].append(42)
    original = state(h)
    expected = h.copy()
    with rt.capture_dispatch() as hits, rt.accelerate_fits_header_copies():
        out = h.copy()
    assert inspect(h, out) == inspect(h, expected)
    assert out._keyword_indices == {"EXPTIME": list(range(9))}
    assert all(t.extra is c.extra for t in out.cards)
    out["EXPTIME", 1] = 3
    assert out["EXPTIME", 0] == 42 and out["EXPTIME", 1] == 3
    out.remove("EXPTIME")
    assert out["EXPTIME"] == 3 and h["EXPTIME"] == 42
    assert state(h) == original
    assert hits[ROUTE] == int(SUPPORTED)


@pytest.mark.parametrize(
    "mode", ["hierarch", "rvkc", "long", "config", "hook", "registry", "subclass", "disabled"]
)
def test_unusual_state_and_replacements(mode, monkeypatch):
    class Other(Header):
        pass

    h = header()
    if mode == "hierarch":
        h.append(Card("HIERARCH long name", "x"))
    if mode == "rvkc":
        h.append(Card("DP1.AXIS.1", 2))
    if mode == "long":
        h.cards[0].custom = 1
        for i in range(25):
            setattr(h.cards[0], f"custom{i}", i)
    if mode == "subclass":
        h = Other(h)
    if mode == "hook":
        monkeypatch.setattr(Card, "__copy__", lambda self: Card("ALT", 1), raising=False)
    if mode == "registry":
        monkeypatch.setitem(copyreg.dispatch_table, Card, lambda c: (Card, ("ALT", 1)))
    if mode == "config":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    if mode == "disabled":
        monkeypatch.setattr(Card, "normalize_keyword", classmethod(lambda cls, k: k.lower()))
    expected = h.copy()
    with rt.capture_dispatch() as hits, rt.accelerate_fits_header_copies():
        out = h.copy()
    assert type(expected) is type(out) and out.tostring() == expected.tostring()
    assert out._keyword_indices == expected._keyword_indices
    assert hits[ROUTE] == 0


def test_failed_copy_one_hook_and_restoration():
    seen = []
    original = Header.copy

    class Refuses(Card):
        def __copy__(self):
            seen.append(True)
            raise RuntimeError("custom copy")

    h = header()
    h.append(Refuses("CUSTOM", 1))
    with pytest.raises(RuntimeError, match="custom copy"), rt.accelerate_fits_header_copies():
        h.copy()
    assert seen == [True] and Header.copy is original


def test_live_context_nested_replacement_and_slot_cache(monkeypatch):
    original = Header.copy
    h = header()

    def visit():
        with rt.capture_dispatch() as c:
            h.copy()
        return c[ROUTE]

    monkeypatch.delattr(Card, "__slotnames__", raising=False)
    with rt.accelerate_fits_header_copies(), rt.accelerate_fits_header_copies():
        assert visit() == int(SUPPORTED)
        if SUPPORTED:
            assert vars(Card)["__slotnames__"] == []
        with rt.use_backend("astropy"):
            assert visit() == 0
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(visit).result() == 0
    assert Header.copy is original

    def other(self):
        return original(self)

    try:
        with rt.accelerate_fits_header_copies():
            Header.copy = other
        assert Header.copy is other
    finally:
        Header.copy = original


def test_ccd_hdu_output_and_input_state():
    def build(active):
        h = header()
        x = np.arange(256, dtype=np.uint16).reshape(16, 16)
        ccd = CCDData(x, unit="adu", meta=h)
        stream = io.BytesIO()
        with (
            warnings.catch_warnings(record=True) as seen,
            rt.capture_dispatch() as calls,
            rt.accelerate_fits_header_copies() if active else nullcontext(),
        ):
            out = ccd.to_hdu()
            before = state(out[0].header)
            assert np.shares_memory(out[0].data, ccd.data)
            out.writeto(stream)
        return (
            state(h),
            before,
            stream.getvalue(),
            [(w.category, str(w.message)) for w in seen],
        ), calls

    expected, _ = build(False)
    actual, hits = build(True)
    assert expected == actual and hits[ROUTE] == 2 * int(SUPPORTED)


@pytest.mark.parametrize("size", [32, 33])
def test_card_state_size_boundary(size):
    h = header(8)
    last = h.cards[-1]
    for index in range(size - len(vars(last))):
        setattr(last, f"extra{index}", {"index": index})
    assert len(vars(last)) == size
    original = state(h)
    expected = inspect(h, h.copy())
    with rt.capture_dispatch() as hits, rt.accelerate_fits_header_copies():
        actual = h.copy()
    assert inspect(h, actual) == expected
    assert state(h) == original
    assert hits[ROUTE] == int(SUPPORTED and size == 32)


@pytest.mark.skipif(not SUPPORTED, reason="CPython 3.12 FITS header copy path")
def test_maximum_header_size_preserves_duplicate_positions():
    # Exercise the two sides of the allocation limit with a single shared
    # source card. Inspect every output position and release each large copy
    # before constructing the next one.
    limit = 262_144
    src = Card("VISIT", 42)
    header = Header([src] * (limit + 1))
    for n in (limit + 1, limit):
        assert len(header) == n
        for active in (False, True):
            with (
                rt.capture_dispatch() as calls,
                rt.accelerate_fits_header_copies() if active else nullcontext(),
            ):
                output = header.copy()
            assert calls[ROUTE] == int(active and n == limit)
            assert output._keyword_indices == {"VISIT": list(range(n))}
            assert len(output) == n
            assert len({id(c) for c in output._cards}) == n
            assert all(c is not src and vars(c) == vars(src) for c in output._cards)
            output["VISIT", n - 1] = -1
            assert src.value == output["VISIT", 0] == 42
            assert output["VISIT", n - 1] == -1
            del output
        if n > limit:
            del header[-1]
