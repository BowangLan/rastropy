"""Retained FITS columns, memory-map ownership and the timing of finalization."""

import gc
import hashlib
import pickle
import sys
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import BinTableHDU, FITS_rec

import rastropy as rt
from rastropy import _fits_detach as impl

SCOPE = rt.accelerate_fits_close
SUPPORTED = impl._SUPPORTED
ACTIVE = pytest.mark.skipif(not SUPPORTED, reason="qualified FITS column release build required")
NATIVE = ("fits.HDUList.close", "rust", "column copies")
REFERENCE = ("fits.HDUList.close", "astropy", "column copies")
FORMATS = ("B", "I", "J", "K", "E", "D", "C", "M", "L", "7A", "3E", "4J", "2M", "4X")
LIMIT = 16384


def fingerprint(value):
    return hashlib.sha256(value).digest()


def image(a):
    chain = []
    current = a
    while isinstance(current, np.ndarray):
        chain.append(
            (type(current), current.dtype, current.shape, current.strides, current.flags.num)
        )
        current = current.base
    return chain, type(current), fingerprint(a.tobytes())


def create(path, n=LIMIT, formats=FORMATS, hdus=1):
    columns = [fits.Column(name=f"F{i}", format=f) for i, f in enumerate(formats)]
    table = BinTableHDU.from_columns(columns, nrows=n)
    if formats == FORMATS and n:
        index = np.arange(n)
        table.data["F0"] = index
        table.data["F2"] = -index
        table.data["F3"] = (1 << 54) + index
        table.data["F4"] = np.resize(np.array([-0.0, np.nan, np.inf, -np.inf, 1.5]), n)
        table.data["F5"] = np.arange(n) / 100
        table.data["F6"] = 1.0 + 1j * index
        table.data["F7"] = index + 1j
        table.data["F8"] = (index % 3) != 0
        table.data["F9"] = np.resize(["AZ", " A", "cat 123", "z"], n)
        for k in (10, 11, 12):
            table.data[f"F{k}"][:] = index[:, None]
        table.data["F13"][:] = (index[:, None] % (2 + np.arange(4))) == 0
    fits.HDUList([fits.PrimaryHDU(), table, *(table.copy() for _ in range(hdus - 1))]).writeto(path)
    return path


@pytest.fixture(scope="module")
def file(tmp_path_factory):
    return create(tmp_path_factory.mktemp("fits-columns") / "input.fits")


def observe(path, scope, *, mode="readonly", keep="arrays", letter="F2", field=False):
    before = fingerprint(path.read_bytes())
    with warnings.catch_warnings(record=True) as notes, rt.capture_dispatch() as counts, scope():
        warnings.simplefilter("always")
        with fits.open(path, mode=mode, memmap=True) as hdus:
            hdu = hdus[1]
            record = hdu.data
            cols = hdu.columns
            refs = weakref.ref(record)
            names = [col.name for col in cols]
            if field:
                # Conversions can allocate a lazy cache on the FITS_rec.
                for name in names:
                    record[name]
            if mode == "readonly" and "F2" in names:
                # Copy-on-write edits are visible to retained columns, not the file.
                cols["F2"].array[-1] = 123
            start = [(c.name, str(c.format), image(c.array)) for c in cols]
            old = [c.array for c in cols] if keep == "arrays" else []
            saved = cols[letter] if letter else cols[0]
            if keep != "record":
                del record
        delayed = keep == "record"
        assert (refs() is not None) == delayed
        assert hdu._file.closed and "data" not in vars(hdu)
        assert hdu.columns is cols and saved in cols
        assert hdu._file._mmap is None
        if delayed:
            assert all(np.shares_memory(x.array, record) for x in cols)
            assert not counts
            del record
            assert refs() is None
        assert all(x.array.flags.owndata and x.array.base is None for x in cols)
        assert all(x.array.flags.c_contiguous and x.array.flags.writeable for x in cols)
        assert len({id(x.array) for x in cols}) == len(cols)
        after = []
        for (name, fmt, state), c in zip(start, cols, strict=True):
            a = c.array
            assert (c.name, str(c.format)) == (name, fmt)
            assert state[-1] == fingerprint(a.tobytes())
            after.append((image(a), c._parent_fits_rec, fingerprint(pickle.dumps(a, 5))))
        if old:
            for a, c in zip(old, cols, strict=True):
                assert not np.shares_memory(a, c.array)
                assert a.tobytes() == c.array.tobytes()
            if len(old[0]) and mode == "readonly":
                old[0][0] = 11
                assert (cols[0].array[0] != 11).all()
        if len(saved.array):
            saved.array[0] = 97
            assert (saved.array[0] == 97).all()
        hdus.close()
        stable = [image(c.array) for c in cols]
    assert fingerprint(path.read_bytes()) == before
    return (start, after, stable, [(w.category, str(w.message)) for w in notes]), counts


def compare(path, *, expected=NATIVE, scope=SCOPE, **kwargs):
    baseline, none = observe(path, nullcontext, **kwargs)
    current, calls = observe(path, scope, **kwargs)
    assert not none and current == baseline
    assert calls == ({expected: 1} if expected and SUPPORTED else {})


@pytest.mark.parametrize("mode", ("readonly", "denywrite"))
@pytest.mark.parametrize("keep", ("arrays", "columns", "record"))
@pytest.mark.parametrize("field", (True, False))
def test_lifetime_across_close(file, mode, keep, field):
    compare(file, mode=mode, keep=keep, field=field, expected=None if keep == "record" else NATIVE)


@pytest.mark.parametrize("n", (1, 63, 64, 65, LIMIT - 1, LIMIT, LIMIT + 1, 2 * LIMIT + 63))
def test_record_and_tile_boundaries(tmp_path, n):
    path = create(tmp_path / "n.fits", n)
    compare(path, expected=NATIVE if n >= LIMIT else None)


@pytest.mark.parametrize("fields", (7, 8, 13, 33))
@pytest.mark.parametrize("fmt", ("D", "2E", "3I", "C"))
def test_field_count_and_size(tmp_path, fields, fmt):
    path = create(tmp_path / "layout.fits", formats=(fmt,) * fields)
    total = LIMIT * fields * (6 if fmt == "3I" else 8)
    expected = NATIVE if fields >= 8 and total >= (1 << 20) else None
    compare(path, expected=expected)


@pytest.mark.parametrize("width", (17, 65, 256, 257, 296, 511, 512, 513))
def test_element_width(tmp_path, width):
    path = create(tmp_path / "large.fits", formats=("B", "D", "J", "K", "E", "I", "M", f"{width}B"))
    compare(
        path,
        expected=NATIVE
        if width <= 512 and width + 43 >= 64
        else REFERENCE
        if width > 512
        else None,
    )


@pytest.mark.parametrize("stage", ("no-data", "uncached", "one-column", "whole-record", "view"))
def test_references_control_when_cleanup_runs(file, stage):
    def run(scope):
        with rt.capture_dispatch() as calls, scope():
            with fits.open(file, memmap=True) as hdus:
                hdu = hdus[1]
                if stage == "no-data":
                    assert "data" not in vars(hdu)
                else:
                    data = hdu.data
                    ref = weakref.ref(data)
                    if stage == "one-column":
                        column = data.columns[1]
                    if stage == "whole-record":
                        held = data
                    if stage == "view":
                        held = data[15::3]
                    del data
            if stage == "no-data":
                return tuple(vars(hdu)), calls
            if stage == "one-column":
                return (image(column.array), ref() is None), calls
            if stage in ("whole-record", "view"):
                result = (image(held), fingerprint(held["F0"].tobytes()), ref() is None)
                del held
                gc.collect()
                return (*result, ref() is None), calls
            return ref() is None, calls

    first, c1 = run(nullcontext)
    second, c2 = run(SCOPE)
    assert first == second and not c1 and not c2


@pytest.mark.parametrize("memmap, mode", [(False, "readonly"), (True, "update"), (True, "append")])
def test_writable_and_unmapped_files_delegate(tmp_path, memmap, mode):
    def run(scope, path):
        create(path)
        with (
            rt.capture_dispatch() as calls,
            scope(),
            fits.open(path, mode=mode, memmap=memmap) as hdus,
        ):
            h = hdus[1]
            h.data["F4"][-1] = 2
            cols = h.columns
            if mode == "update":
                h.header["OBSERVER"] = "test"
        with fits.open(path, memmap=False) as again:
            end = again[1].data["F4"][-1]
            assert (end == 2.0) == (mode == "update")
        assert not calls
        return fingerprint(path.read_bytes()), image(cols[4].array), "data" in vars(h)

    assert run(nullcontext, tmp_path / "a.fits") == run(SCOPE, tmp_path / "b.fits")


def test_multiple_extensions_and_explicit_close(tmp_path):
    path = create(tmp_path / "many.fits", hdus=3)
    saved = FITS_rec.__del__
    with SCOPE(), rt.capture_dispatch() as calls:
        hdus = fits.open(path, memmap=True)
        cols = []
        for h in hdus[1:]:
            h.data["F2"][-1] = len(cols)
            cols.append(h.columns)
        hdus.close()
        hdus.close()
        assert [c[2].array[-1] for c in cols] == [0, 1, 2]
        assert all(c[2].array.flags.owndata for c in cols)
        assert FITS_rec.__del__ is saved
    assert calls == ({NATIVE: 3} if SUPPORTED else {})


def test_close_during_exception_and_reopen(file):
    previous = BinTableHDU._close, FITS_rec.__del__
    with pytest.raises(ValueError, match="aborted"), SCOPE(), rt.capture_dispatch() as calls:
        with fits.open(file, memmap=True) as hdus:
            hdu = hdus[1]
            hdu.data["F3"][0] = -66
            col = hdu.columns["F3"]
            raise ValueError("aborted")
    assert col.array[0] == -66 and col.array.flags.owndata
    assert (BinTableHDU._close, FITS_rec.__del__) == previous
    assert "_close" not in vars(BinTableHDU)
    assert calls == ({NATIVE: 1} if SUPPORTED else {})
    with fits.open(file) as again:
        assert again[1].data["F3"][0] == 1 << 54


@pytest.mark.parametrize("state", ("env", "backend", "nested", "other", "foreign"))
def test_scope_and_restore(file, state, monkeypatch):
    saved = BinTableHDU._close, FITS_rec.__del__
    if state == "env":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "True")
    with rt.use_backend("astropy") if state == "backend" else nullcontext(), SCOPE():
        if state in ("env", "backend") or not SUPPORTED:
            assert (BinTableHDU._close, FITS_rec.__del__) == saved
        if state == "other":
            data, calls = Context().run(observe, file, nullcontext)
        elif state == "foreign":
            with ThreadPoolExecutor(1) as pool:
                data, calls = pool.submit(copy_context().run, observe, file, nullcontext).result()
        else:
            data, calls = observe(file, SCOPE)
    assert (BinTableHDU._close, FITS_rec.__del__) == saved
    assert "_close" not in vars(BinTableHDU)
    assert data == observe(file, nullcontext)[0]
    assert calls == ({NATIVE: 1} if state == "nested" and SUPPORTED else {})


def test_no_override_of_third_party_close(file, monkeypatch):
    original = BinTableHDU._close
    invocations = []

    def replacement(*a, **kw):
        invocations.append(True)
        return original(*a, **kw)

    monkeypatch.setattr(BinTableHDU, "_close", replacement)
    compare(file, expected=None)
    assert len(invocations) >= 2 and BinTableHDU._close is replacement


def test_no_override_of_foreign_finalizer(file, monkeypatch):
    original = FITS_rec.__del__
    invocations = []

    def replacement(data):
        invocations.append(data.shape)
        return original(data)

    monkeypatch.setattr(FITS_rec, "__del__", replacement)
    compare(file, expected=None)
    assert invocations.count((LIMIT,)) >= 2 and FITS_rec.__del__ is replacement


@ACTIVE
@pytest.mark.parametrize("error", (ValueError, RuntimeError, MemoryError))
def test_partial_private_copy_falls_back_before_publication(file, error, monkeypatch):
    reference, _ = observe(file, nullcontext)
    failures = []
    unraisable = []

    def fail(sources, targets):
        targets[0][:] = 0xAA
        targets[-1][-8:] = 0xFF
        failures.append(len(sources))
        raise error("injected before publication")

    monkeypatch.setattr(impl, "_COPY", fail)
    monkeypatch.setattr(impl._native, "record_fields", fail)
    monkeypatch.setattr(sys, "unraisablehook", unraisable.append)
    result, calls = observe(file, SCOPE)
    assert failures == [len(FORMATS)] and not unraisable
    assert result == reference and calls == {REFERENCE: 1}


@ACTIVE
def test_array_finalization_hooks_retain_reference_order(file):
    def run(scope):
        events = []
        with rt.capture_dispatch() as calls, scope(), fits.open(file, memmap=True) as hdus:
            h = hdus[1]
            before = image(h.data["F2"])
            cols = h.columns
            ref = weakref.ref(cols[2].array, lambda x: events.append(True))
        assert ref() is None and events == [True]
        return (before, image(cols[2].array)), calls

    base, none = run(nullcontext)
    actual, calls = run(SCOPE)
    assert not none and base == actual and calls == {REFERENCE: 1}


@ACTIVE
def test_replacement_at_entry_and_exit(monkeypatch):
    original = BinTableHDU._close

    def foreign(*args, **kwargs):
        return original(*args, **kwargs)

    with SCOPE():
        assert BinTableHDU._close is not original
        BinTableHDU._close = foreign
    try:
        assert BinTableHDU._close is foreign
    finally:
        del BinTableHDU._close
    with monkeypatch.context() as mp:
        mp.setattr(impl._native, "record_fields", None)
        with SCOPE():
            assert BinTableHDU._close is original


@ACTIVE
def test_runtime_disable_after_entry(file):
    with SCOPE(), rt.use_backend("astropy"):
        compare(file, expected=None)
    compare(file)


@pytest.mark.parametrize("hold", ("none", "column", "data", "array"))
def test_immediate_release_without_cyclic_collection(file, hold):
    """A closed HDU and ~100 MB of columns per FT2 file must not wait for GC."""

    def run(scope):
        with scope(), rt.capture_dispatch() as calls:
            with fits.open(file, memmap=True) as hdus:
                h = hdus[1]
                d = h.data
                c = h.columns[4]
                a = c.array
                watches = [weakref.ref(obj) for obj in (hdus, h, d, c, a)]
                live = {"none": None, "column": c, "data": d, "array": a}[hold]
                del d, c, a
            watches.append(weakref.ref(h.columns[4].array))
            del hdus, h
            at_close = tuple(ref() is not None for ref in watches)
            del live
            after = tuple(ref() is not None for ref in watches)
        return (at_close, after), calls

    was_enabled = gc.isenabled()
    gc.disable()
    try:
        base, empty = run(nullcontext)
        observed, calls = run(SCOPE)
        assert not empty
        assert not any(base[-1])
        assert base == observed
        assert calls == ({NATIVE: 1} if SUPPORTED and hold != "data" else {})
    finally:
        if was_enabled:
            gc.enable()


@pytest.mark.parametrize("companion", ("fits", "fits_columns", "fits_tables", "geodetic"))
@pytest.mark.parametrize("outer", (True, False))
def test_other_scopes_restore_and_do_not_hide_detach(file, companion, outer):
    from contextlib import ExitStack, contextmanager

    @contextmanager
    def both():
        other = getattr(rt, "accelerate_" + companion)
        pair = (SCOPE, other) if outer else (other, SCOPE)
        with ExitStack() as stack:
            for scope in pair:
                stack.enter_context(scope())
            yield

    before = BinTableHDU._close, FITS_rec.__del__
    reference, _ = observe(file, nullcontext)
    actual, calls = observe(file, both)
    assert reference == actual and (BinTableHDU._close, FITS_rec.__del__) == before
    assert calls[NATIVE] == int(SUPPORTED)


def test_command_line_closing_fits(file, tmp_path):
    import json
    import os
    import subprocess

    script = tmp_path / "retain.py"
    script.write_text("""
import hashlib,sys
from astropy.io import fits
with fits.open(sys.argv[1],memmap=True) as hdus:
    rec=hdus[1].data
    cols=hdus[1].columns
    del rec
print([(c.name,c.array.flags.owndata,hashlib.sha256(c.array.tobytes()).hexdigest()) for c in cols])
""")

    def launch(*args):
        return subprocess.run(
            [sys.executable, "-B", *args, str(script), str(file)],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
            env=dict(os.environ, PYTHONPATH=str(Path(rt.__file__).parents[1])),
        )

    original = launch()
    fast = launch("-m", "rastropy", "--scope", "fits-close", "--audit")
    assert fast.stdout == original.stdout and not original.stderr
    expected = (
        [dict(operation=NATIVE[0], backend="rust", reason=NATIVE[2], calls=1)] if SUPPORTED else []
    )
    assert json.loads(fast.stderr) == {"rastropy_dispatch": expected}
