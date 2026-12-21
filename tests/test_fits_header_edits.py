"""Differential observations of Header.strip, bulk deletion and HDU construction."""

import io
import itertools
import sys
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import Card, Header
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_header_edits as edits

SUPPORTED = astropy.__version__ == "7.2.4" and sys.implementation.name == "cpython"
STRIP = ("fits.Header.strip", "rust", "structural")
DELETE = ("fits.Header.__delitem__", "rust")
scope = rt.accelerate_fits_header_edits


def test_readme_fits_example():
    """Run the exact introductory example and check the two claimed native calls."""
    readme = Path(__file__).resolve().parents[1] / "docs/guide/calls.md"
    example = readme.read_text().split("### What changes in my code?", 1)[1]
    code = example.split("```python\n", 1)[1].split("```", 1)[0]
    namespace = {}
    with rt.capture_dispatch() as calls:
        exec(compile(code, str(readme), "exec"), namespace)
    original, fast = namespace["original"], namespace["fast"]
    assert type(original) is type(fast) is fits.PrimaryHDU
    assert original.header.tostring() == fast.header.tostring()
    assert original.header is not fast.header
    assert original.data is fast.data is namespace["image"]
    assert namespace["table"].header["TFIELDS"] == 8
    if SUPPORTED:
        assert calls[STRIP] == 1
        if sys.version_info[:2] == (3, 12):
            assert calls[("fits.Header.copy", "rust", "shallow cards")] == 1


def template(n=24):
    cards = [("XTENSION", "BINTABLE"), ("NAXIS", 2), ("NAXIS1", 24), ("NAXIS2", 4), ("TFIELDS", n)]
    cards.extend((base + str(i), i) for i in range(1, n + 1) for base in ("TFORM", "TTYPE"))
    cards.extend(
        [
            ("NAXIS1", 42),
            ("TFORM2", "D"),
            ("TFORM02", 2),
            ("TTYPE0", 0),
            ("TUNIT999", "m"),
            ("THEAP", 32),
            ("OBJECT", "field"),
            ("COMMENT", "A"),
            ("HISTORY", "B"),
            ("COMMENT", "C"),
            ("", "unkeyed"),
            ("TFIELDS", 1),
        ]
    )
    return Header(cards)


def observe(create, op, active):
    h = create()
    cards, index, rvkc = h._cards, h._keyword_indices, h._rvkc_indices
    old = dict(index)
    held = list(cards)
    numbers = {id(c): i for i, c in enumerate(held)}
    out = None
    failure = None
    with (
        warnings.catch_warnings(record=True) as caught,
        rt.capture_dispatch() as calls,
        scope() if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            out = op(h)
        except Exception as exc:
            failure = type(exc), str(exc)
    state = (
        out,
        failure,
        [(w.category, str(w.message)) for w in caught],
        cards is h._cards,
        index is h._keyword_indices,
        rvkc is h._rvkc_indices,
        h._modified,
        [numbers[id(c)] for c in cards],
        [(key, tuple(values), values is old[key]) for key, values in index.items()],
        [(key, tuple(values)) for key, values in old.items()],
        [(key, tuple(values)) for key, values in rvkc.items()],
        [vars(c).copy() for c in held],
    )
    # Use existing cards and indices again after the operation, including empty headers.
    h.append(("OBJECT", "extra"), end=True)
    return (state, h.tostring(), list(h), h["OBJECT"], h.count("OBJECT")), calls


def both(create, op):
    expect, _ = observe(create, op, False)
    actual, calls = observe(create, op, True)
    assert actual == expect
    return calls


@pytest.mark.parametrize("n", [0, 1, 2, 3, 9, 10, 99, 100, 999])
@pytest.mark.parametrize("lazy", [True, False])
def test_numbered_keywords_and_duplicate_survivors(n, lazy):
    h = template(min(n, 25))
    h["TFIELDS"] = n
    for base in (
        "TFORM",
        "TSCAL",
        "TZERO",
        "TNULL",
        "TTYPE",
        "TUNIT",
        "TDISP",
        "TDIM",
        "THEAP",
        "TBCOL",
    ):
        for suffix in (str(n), str(n + 1), "00", "1", "01"):
            if len(base + suffix) > 8:
                continue
            h.append((base + suffix, 7), end=True)
    text = h.tostring()
    calls = both(lambda: Header.fromstring(text) if lazy else h.copy(), lambda x: x.strip())
    if SUPPORTED:
        assert calls == {STRIP: 1}


@pytest.mark.parametrize(
    "key",
    [
        "T*",
        "coM?enT",
        "NAXIS...",
        "HISTORY",
        "TTYPE1",
        "*",
        "NOPE*",
        "[?",
        "T*N",
        slice(None),
        slice(3, -10),
        slice(-1, 2, -3),
        slice(None, None, -1),
        slice(14, 15),
        slice(7, 15),
        slice(20, 1),
        slice(None, None, 0),
        slice("bad", 3),
        999,
    ],
)
def test_bulk_deletion(key):
    calls = both(template, lambda h: h.__delitem__(key))
    if SUPPORTED and type(key) is slice and key.step != 0 and type(key.start) is not str:
        assert bool(calls) == (
            (key.step is None or key.step > 0) and len(range(*key.indices(len(template())))) >= 8
        )
    if SUPPORTED and key in ("T*", "coM?enT", "*", "NOPE*"):
        assert calls == {(*DELETE, "wildcard"): 1}


@settings(max_examples=100, deadline=None, derandomize=True)
@given(
    st.lists(
        st.sampled_from(
            [
                "SIMPLE",
                "NAXIS",
                "NAXIS1",
                "NAXIS2",
                "NAXIS3",
                "TFIELDS",
                "TTYPE2",
                "TTYPE3",
                "THEAP",
                "THEAP1",
                "TUNIT1",
                "TUNIT01",
                "ZTF",
                "A",
                "COMMENT",
                "HISTORY",
                "",
            ]
        ),
        min_size=16,
        max_size=100,
    ),
    st.integers(-120, 120),
    st.integers(-120, 120),
    st.integers(-6, 6),
)
def test_generated_sequences(keys, start, stop, stride):
    def create():
        return Header([(k, 2 if k in ("NAXIS", "TFIELDS") else str(i)) for i, k in enumerate(keys)])

    def run(h):
        del h[start:stop:stride]
        h.strip()
        del h["T*"]
        h.strip()

    both(create, run)


@pytest.mark.parametrize("name", ["NAXIS", "TFIELDS"])
@pytest.mark.parametrize("value", [None, -1, 0.25, "bad", np.int64(3), False, 1000])
def test_invalid_counts_and_partial_state(name, value):
    def create():
        h = template()
        h[name] = value
        return h

    both(create, lambda h: h.strip())


@pytest.mark.parametrize("n", [15, 16, 17, 2000])
def test_dispatch_boundary_and_no_mutation_without_matches(n):
    calls = both(lambda: Header([("FOO", 1)] * n), lambda h: h.strip())
    if SUPPORTED:
        assert bool(calls) == (n >= 16)


def test_native_rejection_preserves_inputs():
    if not SUPPORTED:
        pytest.skip("requires pinned implementation")
    for flaw in (
        "order",
        "missing",
        "position",
        "negative",
        "shared",
        "count",
        "selection",
        "twice",
    ):
        h = template()
        m = h._keyword_indices
        if flaw == "order":
            m["COMMENT"].reverse()
        if flaw == "missing":
            del m["OBJECT"]
        if flaw == "position":
            m["NAXIS"][0] = len(h)
        if flaw == "negative":
            m["NAXIS"][0] = -1
        if flaw == "shared":
            m["TFIELDS"] = m["NAXIS1"]
        selected = {"selection": [len(h)], "twice": [3, 3]}.get(flaw)
        before = list(h._cards), {k: list(v) for k, v in m.items()}
        assert (
            edits._COMPACT(h._cards, m, Card, 2, 1000 if flaw == "count" else 3, selected) is None
        )
        assert before == (h._cards, dict(m))


def test_fallbacks_and_scopes(monkeypatch):
    class Other(Header):
        pass

    class Count(Card):
        visits = 0

        @Card.value.getter
        def value(self):
            type(self).visits += 1
            return 2

    def call(h):
        with rt.capture_dispatch() as calls:
            h.strip()
        return calls

    h = template()
    h._cards[1] = Count("NAXIS", 2)
    Count.visits = 0
    original = Header.strip, Header.__delitem__
    with pytest.raises(RuntimeError, match="exit"):
        with scope(), scope():
            assert not call(h)
            assert Count.visits == 1
            assert not call(Other(template()))
            with rt.use_backend("astropy"):
                assert not call(template())
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(copy_context().run, call, template()).result()
            h = template()
            ref = weakref.ref(h._cards[1])
            assert not call(h)
            assert ref() is None
            with monkeypatch.context() as patch:
                patch.setattr(
                    Header,
                    "_updateindices",
                    lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("exit")),
                )
                call(template())
    assert original == (Header.strip, Header.__delitem__)


@pytest.mark.parametrize(
    "kind,dtype", list(itertools.product([fits.PrimaryHDU, fits.ImageHDU], ["u2", "f4", ">f8"]))
)
def test_image_header_and_bytes(kind, dtype):
    def run(active):
        tab = fits.BinTableHDU.from_columns(
            [fits.Column(name=f"B{i}", array=np.arange(5), format="J") for i in range(40)]
        )
        tab.header["OBJECT"] = "target"
        data = np.arange(80, dtype=dtype).reshape(8, 10)
        stream = io.BytesIO()
        with rt.capture_dispatch() as calls, scope() if active else nullcontext():
            result = kind(data, header=tab.header)
            result.header["OBJECT"] = "other"
            result.writeto(stream)
            state = (
                stream.getvalue(),
                result.data is data,
                result.header.tostring(),
                tab.header.tostring(),
                tab.header["OBJECT"],
                data.tobytes(),
            )
        return state, calls

    expected, _ = run(False)
    actual, calls = run(True)
    assert actual == expected
    if SUPPORTED:
        assert calls[STRIP] >= 1


@pytest.mark.parametrize("position", [0, 1, 2])
def test_reject_array_containers(position):
    h = template()
    args = [h._cards, h._keyword_indices, Card, 2, 3]
    args[position] = np.arange(20)[::2]
    with pytest.raises(TypeError):
        edits._COMPACT(*args)
    assert h == template()


def test_maps_edges_and_written_files(tmp_path):
    from examples.sdss_redshift_maps import sky_counts, write_maps

    table = fits.BinTableHDU.from_columns(
        [
            fits.Column(name=k, format="D", array=v)
            for k, v in {
                "RA": [0, 359.99, 1, 360, -1, 1, 1, 1, 1, 1, 1, np.nan],
                "DEC": [-90, 90, np.nextafter(0.0, -1.0), 0, 0, -91, 91, 0, 0, np.nan, 0, 0],
                "Z_PIPE": [0, np.nextafter(5.0, 0.0), 0.25, 1, 1, 1, 1, -0.1, 5, 1, np.inf, 0],
            }.items()
        ]
    )
    for i in range(16):
        table.header[f"USER{i}"] = i
    maps = sky_counts(table.data)
    assert maps.shape == (20, 180, 360) and maps.dtype == np.int32
    assert maps.sum() == 3
    assert maps[0, 0, 359] == maps[19, 179, 0] == maps[1, 89, 358] == 1
    path = tmp_path / "catalog.fits"
    table.writeto(path)
    before = path.read_bytes()
    ref, fast = tmp_path / "stock", tmp_path / "scoped"
    write_maps(path, ref)
    with scope(), rt.accelerate_fits_header_copies(), rt.capture_dispatch() as calls:
        write_maps(path, fast)
        with pytest.raises(FileExistsError):
            write_maps(path, fast)
    if SUPPORTED:
        assert calls[STRIP] == 20
    assert before == path.read_bytes()
    for i, image in enumerate(maps):
        f = f"z{i:02}.fits"
        assert (ref / f).read_bytes() == (fast / f).read_bytes()
        np.testing.assert_array_equal(fits.getdata(fast / f), image)
