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
