"""Compare public CCDData results, exceptions and aliasing with unmodified Astropy."""

import warnings
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty, ccddata

import rastropy as r
from rastropy import _native

OPS = ("add", "subtract", "multiply", "divide")


def image(seed=0, *, sigma=True, mask=True, unit=u.adu, shape=(19, 23)):
    rng = np.random.default_rng(seed)
    data = rng.uniform(-3, 3, shape)
    err = None
    if sigma:
        noise = rng.normal(size=shape)
        noise.flat[:5] = [-0.0, 0.0, np.nan, 2**-100, np.nextafter(2.0**100, 0.0)]
        err = StdDevUncertainty(noise)
    return CCDData(
        data,
        unit=unit,
        uncertainty=err,
        mask=data < -1 if mask else None,
        flags=np.ones(shape, np.int16),
        meta=OrderedDict(gain=1.1, field=("M17", "name")),
    )


def state(frame):
    def plane(array):
        if array is None:
            return None
        return (
            type(array),
            array.dtype,
            array.shape,
            array.strides,
            array.flags.num,
            type(array.base),
            array.tobytes(),
        )

    err = frame.uncertainty
    return (
        type(frame),
        list(vars(frame)),
        type(frame.unit),
        str(frame.unit),
        plane(frame.data),
        plane(frame.mask),
        plane(frame.flags),
        frame.psf,
        frame.wcs,
        type(frame.meta),
        repr(frame.meta),
        None
        if err is None
        else (
            type(err),
            list(vars(err)),
            err.unit is frame.unit,
            err.parent_nddata is frame,
            plane(err.array),
        ),
    )


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("errors", range(4))
@pytest.mark.parametrize("masks", range(4))
def test_dense(op, errors, masks):
    x = image(sigma=errors & 1, mask=masks & 1)
    y = image(1, sigma=errors & 2, mask=masks & 2)
    before = state(x), state(y)
    expected = getattr(x, op)(y)
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope, r.capture_dispatch() as calls:
        actual = getattr(x, op)(y)
    assert scope.restored and scope.arithmetic == 1 and scope.propagated == bool(errors)
    assert calls == {("CCDData." + op, "rust", "pixels and errors"): 1}
    assert state(actual) == state(expected)
    assert actual.flags is None
    actual.data[:] = 12
    if masks:
        actual.mask[:] = False
    if errors:
        actual.uncertainty.array[:] = 1
    assert before == (state(x), state(y))


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("scalar", [2, -0.37, np.float64(0.91), 1.1 * u.electron / u.adu])
def test_scalar(op, scalar):
    x = image(unit=scalar.unit if type(scalar) is u.Quantity else u.one)
    expected = getattr(x, op)(scalar)
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        got = getattr(x, op)(scalar)
    assert state(got) == state(expected)
    assert scope.arithmetic == scope.propagated == 1


def test_copy_padded_frame():
    x = image()
    x = x[:, 1:-1]
    expected = x.copy()
    before = state(x)
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        got = x.copy()
    assert scope.copies == 1 and state(got) == state(expected)
    assert got.flags is expected.flags is x.flags
    assert got.unit is expected.unit is x.unit
    got.meta.clear()
    got.data[:] = got.uncertainty.array[:] = 101
    got.mask[:] = True
    assert state(x) == before


@pytest.mark.parametrize(
    "case", ["zero", "unit", "shape", "keyword", "invalid", "class", "metadata"]
)
def test_delegation(case):
    x = image()
    x.meta["history"] = []
    operations = {
        "zero": lambda: x.divide(0.0),
        "unit": lambda: x.add(1.2 * u.m),
        "shape": lambda: x.multiply(image(shape=(21, 21))),
        "keyword": lambda: x.multiply(2, propagate_uncertainties=False),
        "invalid": lambda: x.multiply(2, impossible=True),
        "class": lambda: CCDData.multiply(x, 2),
        "metadata": lambda: x.copy(),
    }

    def observe():
        original = ccddata._config_ccd_requires_unit
        try:
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                try:
                    result = state(operations[case]())
                except Exception as error:
                    result = type(error), str(error)
            return (
                result,
                [(w.category, str(w.message)) for w in seen],
                ccddata._config_ccd_requires_unit,
            )
        finally:
            ccddata._config_ccd_requires_unit = original

    expected = observe()
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        assert observe() == expected
    assert scope.arithmetic == scope.copies == 0


def test_context_and_binding_restoration():
    x = image()
    before = x.multiply
    original = vars(CCDData)["multiply"]
    expected = state(before(1.5))
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        wrapped = x.multiply
        assert state(before(1.5)) == expected
        with r.use_backend("astropy"):
            assert state(wrapped(1.5)) == expected
        with ThreadPoolExecutor(1) as pool:
            assert state(pool.submit(copy_context().run, wrapped, 1.5).result()) == expected
        assert scope.arithmetic == 0
        assert state(wrapped(1.5)) == expected
    assert state(wrapped(1.5)) == expected
    assert scope.arithmetic == 1
    assert vars(CCDData)["multiply"] is original


def test_native_boundaries():
    x = np.ones(256)
    empty = x[:0]

    def invoke(a=x, b=x, err=x, shape=(16, 16), op=2):
        return _native.ccd_arithmetic(a, b, err, empty, empty, shape, op, 1.0)

    assert invoke() is not None
    assert invoke(b=x[:-1]) is invoke(err=x[::2]) is invoke(op=9) is None
    assert invoke(shape=(16, 17)) is invoke(op=3) is None
    assert invoke(a=np.full_like(x, 2**-100)) is not None
    for value in (-np.nan, np.inf, 2.0**100, np.nextafter(2.0**-100, 0.0)):
        a = np.full_like(x, value)
        assert invoke(a=a) is invoke(err=a) is None
    assert invoke(a=np.full_like(x, np.nan)) is None
    assert invoke(err=np.full_like(x, np.nan)) is not None


@pytest.mark.parametrize("size", [256, 383, 384, 385, 767, 768, 769, 4097])
@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("errors", range(4))
def test_tiles_preserve_dense_broadcast_and_storage(size, op, errors):
    # In particular, the last dense element after a full tile is not a scalar.
    x = image(sigma=errors & 1, shape=(1, size))
    y = image(22, sigma=errors & 2, shape=x.shape)
    for i in (0, min(383, size - 1), size - 1):
        x.data.flat[i] = -0.0
        y.data.flat[i] = -3.25
        if x.uncertainty is not None:
            x.uncertainty.array.flat[i] = -7.125
        if y.uncertainty is not None:
            y.uncertainty.array.flat[i] = -9.875
    if size > 385 and x.uncertainty is not None:
        x.uncertainty.array.flat[384] = np.nan
    expected = getattr(x, op)(y)
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        got = getattr(x, op)(y)
    assert scope.arithmetic == 1 and state(got) == state(expected)


@pytest.mark.parametrize("value", [np.float64(3.93), -1.11, 1.1 * u.electron / u.adu])
def test_scalar_tiles_do_not_advance_the_weight(value):
    x = image(shape=(7, 439))
    x.uncertainty.array.flat[::384] = np.nan
    x.uncertainty.array.flat[383::384] = -(2.0**-100)
    for op in ("multiply", "divide"):
        expected = getattr(x, op)(value)
        with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
            actual = getattr(x, op)(value)
        assert scope.arithmetic == 1 and state(actual) == state(expected)


@pytest.mark.parametrize("position", [0, 383, 384, 767, 768])
@pytest.mark.parametrize("which", range(5))
def test_invalid_tile_cannot_publish_partial_outputs(position, which):
    planes = [np.linspace(1.0, 2.0, 769) for _ in range(5)]
    planes[4] = planes[1] ** 4
    planes[which].view("u8")[position] = 0x7FF0000000000001
    original = [v.tobytes() for v in planes]
    with np.errstate(all="raise"):
        assert _native.ccd_arithmetic(*planes, (1, 769), 3, 1.0) is None
    assert [v.tobytes() for v in planes] == original


def test_late_zero_divisor_keeps_warnings_and_full_result():
    x = image(shape=(1, 769))
    y = image(32, shape=x.shape)
    y.data[0, -1] = -0.0
    with warnings.catch_warnings(record=True) as ref:
        warnings.simplefilter("always")
        expected = x.divide(y)
    with (
        r.accelerate_uncertainties(ccd_arithmetic=True) as scope,
        warnings.catch_warnings(record=True) as got,
    ):
        warnings.simplefilter("always")
        actual = x.divide(y)
    assert ref and [(w.category, str(w.message)) for w in ref] == [
        (w.category, str(w.message)) for w in got
    ]
    assert scope.arithmetic == 0 and state(actual) == state(expected)


def test_source_cache_checks_bytes_after_same_size_edit(tmp_path, monkeypatch):
    import os
    from pathlib import Path

    from rastropy import _ccd_arithmetic as implementation

    src = Path(ccddata.__file__).read_bytes()
    path = tmp_path / "ccddata.py"
    path.write_bytes(src)
    before = path.stat()
    monkeypatch.setattr(ccddata, "__file__", str(path))
    assert implementation._compatible()
    path.write_bytes(src[:-1] + bytes([src[-1] ^ 1]))
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert not implementation._compatible()
    x = image()
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        x.subtract(x)
    assert scope.restored and scope.arithmetic == 0
    path.write_bytes(src)
    assert implementation._compatible()
    path.unlink()
    assert not implementation._compatible()


@pytest.mark.parametrize(
    "size", [256, 383, 384, 385, 767, 768, 769, 1537, 4097, 17 * 384 + 1, 12288, 49153]
)
def test_random_binary64_across_tiles(size):
    """Exercise both signs and every admitted exponent, including the sparse error case."""
    rng = np.random.default_rng(3282026 + size)

    def plane(zeros, missing=False):
        words = rng.integers(0, 2**64, (1, size), dtype=np.uint64)
        words &= np.uint64(0x800FFFFFFFFFFFFF)
        words |= rng.integers(923, 1123, words.shape, dtype=np.uint64) << 52
        a = words.view(np.float64)
        if zeros:
            a.flat[::43] = -0.0
            a.flat[::89] = 0.0
        if missing:
            a.flat[::97] = np.nan
        return a

    def make(err, zeros):
        data = plane(zeros)
        return CCDData(
            data,
            unit=u.adu,
            mask=rng.random(data.shape) < 0.1,
            uncertainty=StdDevUncertainty(plane(True, True)) if err else None,
        )

    cases = []
    for op in OPS:
        for errors in range(4):
            for _ in range(3):
                x = make(errors & 1, True)
                y = make(errors & 2, op != "divide")
                cases.append((op, x, y, state(getattr(x, op)(y))))
    with r.accelerate_uncertainties(ccd_arithmetic=True) as scope:
        for op, x, y, ref in cases:
            assert state(getattr(x, op)(y)) == ref
    assert scope.arithmetic == len(cases) == 48
