"""Check lazy list traversal, real files and lifetime of delayed images."""

import contextvars
import gzip
import inspect
import io
import os
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import header
from astropy.io.fits.hdu import base
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from docs.benchmarks.development370.observations import capture, disjoint, state_digest, transition
from docs.benchmarks.development370.screen import BLOCK, IMAGE, PRIMARY, TABLE
from docs.benchmarks.development372.screen import DQ
from docs.benchmarks.development373.screen import BODY, HUBBLE, SENSOR, STANDALONE
from docs.benchmarks.development374.observations import compare, observe, trace
from rastropy import _fits_open as impl
from rastropy import _native

OPEN = fits.open
SCOPE = rt.accelerate_fits_open
ACTIVE = pytest.mark.skipif(not impl._SUPPORTED, reason="needs a qualified reader")
PRIMARY_HIT = ("fits.open", "rust", "primary")
EXT_HIT = ("fits.open", "rust", "image")
HEADER_HIT = ("fits.open", "rust", "materialize header")
OTHER = ("fits.open", "astropy", "original HDU")
EOF = ("fits.open", "astropy", "end of file")
DTYPES = ("u1", "i2", "i4", "i8", "f4", "f8")


def bindings():
    return (
        vars(base._BaseHDU)["_readfrom_internal"],
        header._DelayedHeader.__get__,
        fits.open,
        fits.HDUList,
        fits.PrimaryHDU,
        fits.ImageHDU,
        vars(fits.Header)["fromstring"],
    )


def pixels(dtype, shape):
    d = np.dtype(dtype).newbyteorder(">")
    a = np.arange(np.prod(shape) * d.itemsize, dtype=np.uint8).view(d)
    if d.kind == "f" and a.size >= 5:
        a[:4] = [0.0, -0.0, np.inf, -np.inf]
        a.view(">u4" if d.itemsize == 4 else ">u8")[4] = (
            0x7FC01234 if d.itemsize == 4 else 0x7FF8000000001234
        )
    return a.reshape(shape)


def make(path, a, *, primary=False, extra=0, checksum=False):
    items = [fits.PrimaryHDU(a)] if primary else [fits.PrimaryHDU(), fits.ImageHDU(a, name="SCI")]
    hdr = items[-1].header
    hdr["XTIME"] = 12.25
    hdr["EXPID"] = "old"
    hdr.append(("EXPID", "again", "duplicate"), end=True)
    hdr["LONG"] = "source" * 41
    hdr.add_history("reduced")
    for j in range(extra):
        hdr["A" + str(j)] = j
    fits.HDUList(items).writeto(path, checksum=checksum)
    return path


@pytest.fixture
def sample(tmp_path):
    return make(tmp_path / "source.fits", pixels("i2", (23, 31)))


def check_calls(path, *, expected=None, **kwargs):
    with rt.capture_dispatch() as calls:
        (outcome, *_), _ = compare(path, SCOPE, **kwargs)
    if expected is not None and impl._SUPPORTED:
        for key, count in expected.items():
            assert calls[key] == count, (calls, key, kwargs)
    return outcome, calls


def test_version_and_signatures():
    before = bindings()
    if (
        sys.platform == "linux"
        and sys.byteorder == "little"
        and getattr(sys, "_is_gil_enabled", lambda: True)()
        and sys.implementation.name == "cpython"
        and (sys.version_info[:2], np.__version__)
        in {((3, 11), "2.4.6"), ((3, 12), "2.5.5"), ((3, 13), "2.5.5")}
        and astropy.__version__ == "7.2.4"
    ):
        assert impl._SUPPORTED
    with SCOPE():
        during = bindings()
        assert during[2:] == before[2:]
        for a, b in zip(before[:2], during[:2], strict=True):
            assert (a is b) is (not impl._SUPPORTED)
            left, right = (getattr(x, "__func__", x) for x in (a, b))
            assert inspect.signature(left) == inspect.signature(right)
    assert bindings() == before


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("shape", [(1,), (5, 9), (2, 3, 4), (1, 2, 3, 4)])
@pytest.mark.parametrize("mapping", [None, False, True])
@pytest.mark.parametrize("primary", [False, True])
def test_lazy_image_and_array_state(tmp_path, dtype, shape, mapping, primary):
    path = make(tmp_path / "field.fits", pixels(dtype, shape), primary=primary)
    out, hits = check_calls(
        path,
        index=0 if primary else 1,
        memmap=mapping,
        expected={
            PRIMARY_HIT: 1,
            EXT_HIT: int(not primary),
            HEADER_HIT: 1 + int(not primary),
            OTHER: 0,
        },
    )
    assert out == "ok", hits


@pytest.mark.parametrize("index", [0, 1, "SCI", ("SCI", 1), -1, 2, -3, "MISSING", ("SCI", 2)])
@pytest.mark.parametrize("lazy", [True, False])
@pytest.mark.parametrize("access", ["header", "delayed"])
def test_selection_and_access_after_file_close(sample, index, lazy, access):
    out, _ = check_calls(sample, index=index, lazy_load_hdus=lazy, access=access)
    assert out == ("error" if index in (2, -3, "MISSING", ("SCI", 2)) else "ok")


@pytest.mark.parametrize("dtype", ["u2", "u4", "u8", "i1"])
@pytest.mark.parametrize("mapping", [False, True, None])
@pytest.mark.parametrize("stored", [False, True])
@pytest.mark.parametrize("primary", [False, True])
def test_scaling_and_strict_mapping(tmp_path, dtype, mapping, stored, primary):
    limits = np.iinfo(dtype)
    a = np.array([limits.min, 0, 1, limits.max], dtype=dtype)
    p = make(tmp_path / "scaled.fits", a, primary=primary)
    marker = PRIMARY_HIT if primary else EXT_HIT
    out, hits = check_calls(
        p,
        index=int(not primary),
        memmap=mapping,
        do_not_scale_image_data=stored,
        expected={marker: int(dtype == "u4")},
    )
    assert out == ("error" if mapping is True and not stored else "ok"), hits


@pytest.mark.parametrize("primary", [True, False])
@pytest.mark.parametrize("verified", [True, False])
@pytest.mark.parametrize("corruption", ["clean", "data", "checksum", "datasum"])
def test_checksum_state_and_replay(tmp_path, primary, verified, corruption):
    p = make(tmp_path / "checked.fits", pixels("i4", (3, 8)), primary=primary, checksum=True)
    buf = bytearray(p.read_bytes())
    i = int(not primary)
    if corruption == "data":
        buf[(i + 1) * BLOCK + 2] ^= 1
    elif corruption != "clean":
        k = buf.index(corruption.upper().encode(), i * BLOCK)
        buf[k + 11] = ord("A" if corruption == "checksum" else "0")
    p.write_bytes(buf)
    opts = dict(checksum=True) if verified else {}
    out, _ = check_calls(
        p,
        index=i,
        expected={PRIMARY_HIT: int(not verified), EXT_HIT: int(not verified and i)},
        **opts,
    )
    assert out == "ok"


@pytest.mark.parametrize(
    "body",
    [SENSOR + BODY, STANDALONE + BODY, PRIMARY + HUBBLE + BODY, PRIMARY + DQ + BODY],
    ids=("sensor", "legacy", "hubble", "dq"),
)
def test_later_edits_across_scopes(tmp_path, body):
    p = tmp_path / "edited.fits"
    p.write_bytes(body)
    index = int(body.startswith(PRIMARY))

    def run(scope):
        with scope(), OPEN(p) as hdus:
            h = hdus[index]
            before = trace(hdus)
            saved = h.header.copy()
            changes = transition(h.header)
            assert saved.tostring() != h.header.tostring()
            disjoint(saved, h.header)
            out = io.BytesIO()
            with warnings.catch_warnings(record=True) as events:
                warnings.simplefilter("always")
                hdus.writeto(out)
            return (
                before,
                changes,
                trace(hdus),
                out.getvalue(),
                [(e.category, str(e.message)) for e in events],
            )

    assert run(nullcontext) == run(SCOPE)
    assert p.read_bytes() == body


@pytest.mark.parametrize("order", ["data", "header", "section"])
@pytest.mark.parametrize("mapping", [False, True, None])
def test_retained_pixels_and_fresh_reads(sample, order, mapping):
    original = sample.read_bytes()

    def run(scope):
        with scope(), OPEN(sample, memmap=mapping) as hdus:
            h = hdus[1]
            if order == "section":
                assert h.section[1:5, 3:7].shape == (4, 4)
            if order == "header":
                assert h.header["XTIME"] == 12.25
            states = [trace(hdus)]
            a = h.data
            assert h.data is a
            states.append(trace(hdus))
            copy = h.copy()
            disjoint(h.header, copy.header)
            assert not np.shares_memory(a, copy.data)
            a[0, 0] = 39
            states.append(trace(hdus))
        assert a[0, 0] == 39
        a[1, 1] = -42
        with scope(), OPEN(sample) as other:
            assert other[1].data[0, 0] != 39
            assert other[1].data[1, 1] != -42
            states.append(trace(other))
        assert sample.read_bytes() == original
        return states, a.tobytes(), copy.data.tobytes()

    assert run(SCOPE) == run(nullcontext)


@pytest.mark.parametrize(
    "extra",
    [
        0,
        22,
        23,
        24,
        25,
        58,
        59,
        60,
        274,
        515,
        556,
        557,
        558,
        559,
        560,
        561,
        574,
        575,
        576,
        577,
        651,
    ],
)
def test_boundaries_and_cursor_position(tmp_path, extra):
    path = make(tmp_path / "headers.fits", pixels("i8", (3, 7)), extra=extra)
    expected = int(path.stat().st_size - 2 * BLOCK <= impl._LIMIT)
    result, _ = check_calls(path, index=1, expected={PRIMARY_HIT: 1, EXT_HIT: expected})
    assert result == "ok"


@pytest.mark.parametrize(
    "prefix",
    [PRIMARY, PRIMARY + IMAGE + BODY, PRIMARY + TABLE, PRIMARY + DQ + BODY],
    ids=("primary", "image", "table", "dq"),
)
@pytest.mark.parametrize(
    "broken", ["short", "null", "multiple", "end", "unsupported", "payload", "excised"]
)
def test_damaged_suffix_preserves_prefix_and_diagnostics(tmp_path, prefix, broken):
    data = {
        "short": IMAGE[:31],
        "null": IMAGE[:-1] + bytes(1) + BODY,
        "multiple": IMAGE.replace(b"END     ", b"PCOUNT  ", 1) + BODY,
        "end": IMAGE.replace(b"END     ", b"STOP    ", 1) + BODY,
        "unsupported": IMAGE.replace(b"XTENSION", b"INVALID ", 1) + BODY,
        "payload": IMAGE,
        "excised": b"",
    }
    p = tmp_path / "bad.fits"
    p.write_bytes(prefix + data[broken])
    for args in (dict(index=0), dict(index=-1, access="header"), dict(access="walk")):
        compare(p, SCOPE, **args)


@ACTIVE
def test_eager_and_lazy_state_in_mixed_file(tmp_path):
    path = tmp_path / "three.fits"
    path.write_bytes(PRIMARY + TABLE + IMAGE + BODY)
    for lazy in (True, False):
        with rt.capture_dispatch() as hits, SCOPE(), OPEN(path, lazy_load_hdus=lazy) as hdus:
            assert list.__len__(hdus) == (1 if lazy else 3)
            assert hits[PRIMARY_HIT] == hits[HEADER_HIT] == 1
            assert hits[OTHER] == hits[EXT_HIT] == int(not lazy)
            loc = hdus[2]
            assert "_header" not in vars(loc)
            assert not loc._data_loaded
            assert loc._header_str == IMAGE.decode("ascii")
            assert hits[OTHER] == hits[EXT_HIT] == 1
            assert loc.fileinfo()["datLoc"] == 3 * BLOCK
            assert loc.size == loc._axes[0] * loc._axes[1] * 4
            assert loc._header_str is None
            assert loc.header is loc.header
            assert hits[HEADER_HIT] == 2
            assert not loc._data_loaded
            assert hdus[1].name == "EVENTS"
            assert len(hdus) == 3
            assert hits[EOF] == 1
        out, _ = check_calls(path, index=2, lazy_load_hdus=lazy, access="walk")
        assert out == "ok"


@pytest.mark.parametrize(
    "form",
    ["gzip", "renamed", "tilde", "stream", "buffer", "missing", "directory", "empty", "inmemory"],
)
def test_other_inputs_and_ownership(sample, tmp_path, form, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    path = sample
    if form == "gzip":
        path = sample.with_suffix(".fits.gz")
        path.write_bytes(gzip.compress(sample.read_bytes()))
    if form == "renamed":
        path = sample.rename(sample.with_suffix(".fit"))
    if form == "tilde":
        path = "~/source.fits"
    if form == "missing":
        path = tmp_path / "absent.fits"
    if form == "directory":
        path = tmp_path / "folder.fits"
        path.mkdir()
    if form == "empty":
        path = tmp_path / "empty.fits"
        path.touch()

    def run(scope):
        if form == "stream":
            arg = sample.open("rb")
        elif form == "buffer":
            arg = io.BytesIO(sample.read_bytes())
        else:
            arg = path

        def read():
            cm = fits.HDUList.fromstring(sample.read_bytes()) if form == "inmemory" else OPEN(arg)
            with cm as hdus:
                return hdus[1].data.tobytes(), hdus[1].header.tostring()

        with scope():
            obs = capture(read)
        closed = getattr(arg, "closed", None)
        if closed is False:
            arg.close()
        return obs, closed

    expected = run(nullcontext)
    with rt.capture_dispatch() as hits:
        got = run(SCOPE)
    assert got == expected
    if form not in ("tilde",):
        assert not any(k[1] == "rust" for k in hits)


@pytest.mark.parametrize(
    "kw",
    [
        {"uint": False},
        {"ignore_blank": True},
        {"scale_back": True},
        {"disable_image_compression": True},
        {"character_as_bytes": True},
        {"checksum": True},
        {"mode": "denywrite"},
        {"mode": "invalid"},
        {"memmap": False, "mode": "invalid"},
        {"mode": "readonly", "checksum": "remove"},
    ],
)
def test_nonstandard_options_keep_original_constructor(sample, kw):
    check_calls(sample, index=1, expected={PRIMARY_HIT: 0, EXT_HIT: 0}, **kw)


@pytest.mark.parametrize("mode", ["append", "update"])
def test_persistent_edits_use_astropy_writer(sample, tmp_path, mode):
    expected = tmp_path / "other.fits"
    expected.write_bytes(sample.read_bytes())

    def update(path):
        with OPEN(path, mode=mode, memmap=False) as hdus:
            if mode == "append":
                hdus.append(fits.ImageHDU(np.arange(5), name="APPENDED"))
            else:
                hdus[1].data[13, 16] = -8
                hdus[1].header["NEWCARD"] = "updated"
            hdus.flush()
        return path.read_bytes()

    original = update(expected)
    with rt.capture_dispatch() as hits, SCOPE():
        assert update(sample) == original
    assert not any(k[1] == "rust" for k in hits)


@pytest.mark.parametrize(
    "option",
    [
        "lazy_load_hdus",
        "enable_uint",
        "strip_header_whitespace",
        "enable_record_valued_keyword_cards",
        "use_memmap",
        "extension_name_case_sensitive",
    ],
)
def test_configuration_is_rechecked_during_lookup(sample, option):
    changed = not getattr(fits.conf, option)
    before = bindings()
    with fits.conf.set_temp(option, changed), SCOPE():
        assert bindings() == before
        expected = capture(lambda: observe(sample, index=1))
    with rt.capture_dispatch() as hits, SCOPE(), fits.conf.set_temp(option, changed):
        assert capture(lambda: observe(sample, index=1)) == expected
    assert not any(k[1] == "rust" for k in hits)


@ACTIVE
def test_aliases_nesting_context_switch_and_thread(sample):
    before = bindings()

    def access():
        with rt.capture_dispatch() as hits, OPEN(sample) as hdus:
            assert hdus[1].data.shape == (23, 31)
        return dict(hits)

    with pytest.raises(LookupError, match="stop"), SCOPE():
        now = bindings()
        assert access() == {PRIMARY_HIT: 1, EXT_HIT: 1, HEADER_HIT: 1}
        with SCOPE():
            assert bindings() == now
        assert bindings() == now
        assert contextvars.Context().run(access) == {OTHER: 2}
        with rt.use_backend("astropy"):
            assert access() == {OTHER: 2}
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(access).result() == {OTHER: 2}
            assert pool.submit(contextvars.copy_context().run, access).result() == {OTHER: 2}
        raise LookupError("stop")
    assert bindings() == before
    assert access() == {}
    with rt.use_backend("astropy"), SCOPE():
        assert bindings() == before


@ACTIVE
@pytest.mark.parametrize("binding", [0, 1])
def test_leave_third_party_patch_in_place(sample, binding, monkeypatch):
    owner, key = [(base._BaseHDU, "_readfrom_internal"), (header._DelayedHeader, "__get__")][
        binding
    ]
    marker = object()
    old = vars(owner)[key]
    # Record an undo before the temporary patch so teardown restores the stock binding.
    monkeypatch.setattr(owner, key, old)
    with SCOPE():
        setattr(owner, key, marker)
    assert vars(owner)[key] is marker
    with SCOPE():
        assert vars(owner)[key] is marker


@ACTIVE
@pytest.mark.parametrize("what", ["registry", "reader", "getter", "class", "pread", "filename"])
def test_live_dependencies(sample, monkeypatch, what):
    baseline = observe(sample, index=1)
    with SCOPE(), rt.capture_dispatch() as calls:
        if what == "registry":
            monkeypatch.setattr(base._BaseHDU, "_hdu_registry", {object})
        if what == "reader":
            monkeypatch.setattr(_native, "fits_delayed_image", None)
        if what == "getter":
            fn = header._DelayedHeader.__get__
            monkeypatch.setattr(header._DelayedHeader, "__get__", lambda *a, **kw: fn(*a, **kw))
        if what == "class":
            original = fits.ImageHDU.__init__
            monkeypatch.setattr(
                fits.ImageHDU, "__init__", wraps(original)(lambda *a, **k: original(*a, **k))
            )
        if what == "pread":
            monkeypatch.setattr(os, "pread", lambda *args: None)
        if what == "filename":
            sample = sample.rename(sample.with_suffix(".dat"))
        assert observe(sample, index=1) == baseline
        if what == "getter":
            monkeypatch.undo()
    assert calls == {OTHER: 2}


@ACTIVE
def test_incompatible_constructor_has_the_same_failure(sample, monkeypatch):
    original = fits.ImageHDU.__init__
    monkeypatch.setattr(fits.ImageHDU, "__init__", lambda *a, **k: original(*a, **k))
    result, calls = check_calls(sample, index=1)
    assert result == "error" and not any(k[1] == "rust" for k in calls)
    with pytest.raises(TypeError, match="save_backup"):
        observe(sample, index=1)


@ACTIVE
@pytest.mark.parametrize("problem", ["short", "error", "changed"])
def test_preview_does_not_consume_bytes_on_decline(sample, monkeypatch, problem):
    expected = capture(lambda: observe(sample, index=1))
    before = impl._peek

    def preview(f, start):
        if problem == "error":
            raise OSError("temporary")
        if problem == "short":
            return None
        raw, plan = before(f, start)
        return bytes([raw[0] ^ 1]) + raw[1:], plan

    monkeypatch.setattr(impl, "_peek", preview)
    with rt.capture_dispatch() as hits, SCOPE():
        assert capture(lambda: observe(sample, index=1)) == expected
        assert not hits[PRIMARY_HIT] and not hits[EXT_HIT] and hits[OTHER] == 2


@ACTIVE
def test_scope_exit_and_independent_headers(sample):
    expected = observe(sample, index=1)
    with rt.capture_dispatch() as hits:
        with SCOPE():
            opened = OPEN(sample)
            image = opened[1]
            assert image._header_str and not image._data_loaded
        with opened:
            old = image.header
            assert image.data[0, 0] == pixels("i2", (23, 31))[0, 0]
            assert state_digest(old) == state_digest(image.header)
    assert hits == {PRIMARY_HIT: 1, EXT_HIT: 1, HEADER_HIT: 1}
    with SCOPE(), OPEN(sample) as a, OPEN(sample) as b:
        disjoint(a[1].header, b[1].header)
        disjoint(a[1].header, old)
        a[1].header["EXPID"] = "changed"
        assert b[1].header["EXPID"] == old["EXPID"] == "old"
        assert a[1]._axes is not b[1]._axes
    assert observe(sample, index=1) == expected


@given(
    dtype=st.sampled_from(DTYPES),
    shape=st.lists(st.integers(1, 5), min_size=1, max_size=5),
    primary=st.booleans(),
    mapping=st.sampled_from([True, None, False]),
    extra=st.integers(0, 100),
    checksum=st.booleans(),
    access=st.sampled_from(["header", "walk", "full", "delayed"]),
)
@settings(max_examples=55, deadline=None)
def test_generated_local_images(dtype, shape, primary, mapping, extra, checksum, access):
    with TemporaryDirectory() as out:
        path = make(
            Path(out) / "field.fits",
            pixels(dtype, shape),
            primary=primary,
            extra=extra,
            checksum=checksum,
        )
        target = PRIMARY_HIT if primary else EXT_HIT
        result, _ = check_calls(
            path,
            index=int(not primary),
            memmap=mapping,
            access=access,
            expected={target: int(len(shape) <= 4)},
        )
        assert result == "ok"
