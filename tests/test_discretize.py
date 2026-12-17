"""Drop-in discretization, including installations outside the native profile."""

import inspect
import subprocess
import sys

import astropy.convolution as reference
import numpy as np
import pytest
from astropy.modeling.models import Gaussian1D, Gaussian2D

import rastropy as rt
import rastropy.convolution as fast
from rastropy import _native, _quadrature
from rastropy.convolution.utils import discretize_model


def test_exports():
    assert fast.discretize_model is discretize_model
    assert fast.utils.discretize_model is discretize_model
    assert inspect.signature(discretize_model) == inspect.signature(reference.discretize_model)
    assert fast.utils.KernelSizeError is reference.utils.KernelSizeError
    assert fast.Gaussian1DKernel is reference.Gaussian1DKernel
    assert fast.Gaussian2DKernel is reference.Gaussian2DKernel
    assert fast.utils.__all__ == reference.utils.__all__


@pytest.mark.parametrize("mode", ["center", "linear_interp", "oversample", "integrate"])
@pytest.mark.parametrize("ndim", [1, 2])
def test_positional_keyword_and_disabled(mode, ndim):
    args = (Gaussian1D(), (-2, 2), None) if ndim == 1 else (Gaussian2D(), (0, 1), (0, 1))
    ref = reference.discretize_model(*args, mode)
    before = (reference.utils.discretize_integrate_1D, reference.utils.discretize_integrate_2D)
    with rt.capture_dispatch() as calls:
        a = discretize_model(*args, mode)
        b = fast.discretize_model(model=args[0], x_range=args[1], y_range=args[2], mode=mode)
        with rt.use_backend("astropy"):
            c = fast.discretize_model(*args, mode=mode)
    for arr in (a, b, c):
        assert (arr.shape, arr.dtype, arr.strides, arr.flags.num, arr.tobytes()) == (
            ref.shape,
            ref.dtype,
            ref.strides,
            ref.flags.num,
            ref.tobytes(),
        )
        assert not np.shares_memory(a, b)
    assert before == (
        reference.utils.discretize_integrate_1D,
        reference.utils.discretize_integrate_2D,
    )
    enabled = mode == "integrate" and _quadrature._SUPPORTED and _native.short_stack_fp_supported()
    assert sum(n for (_, route, _), n in calls.items() if route == "rust") == 2 * enabled


@pytest.mark.parametrize(
    "args,kw",
    [
        ((), {}),
        ((Gaussian1D(),), {"mode": "integrate"}),
        ((Gaussian2D(), (0, 1)), {"mode": "integrate"}),
        ((Gaussian1D(), (0, 1), None, "center"), {"mode": "integrate"}),
        ((Gaussian1D(), (0, 2)), {"mode": "integrate", "factor": 0.5}),
        ((Gaussian1D(), (0, 2)), {"mode": "integrate", "unknown": True}),
        ((Gaussian1D(), (0, 2)), {"mode": "bad_mode"}),
    ],
)
def test_failure_messages_and_no_global_leak(args, kw):
    original = reference.utils.discretize_integrate_1D
    with pytest.raises((ValueError, TypeError)) as expected:
        reference.discretize_model(*args, **kw)
    with pytest.raises(type(expected.value)) as actual:
        discretize_model(*args, **kw)
    assert expected.value.args == actual.value.args
    assert reference.utils.discretize_integrate_1D is original


def test_deep_import_first_and_reload():
    code = """
from rastropy.convolution.utils import discretize_model
import astropy.convolution as reference
import rastropy.convolution as package
from importlib import reload

original = reference.utils.discretize_model
assert original is reference.discretize_model
assert discretize_model is package.discretize_model
assert package.utils is not reference.utils
reload(package)
assert package.utils.discretize_model is package.discretize_model
assert reference.utils.discretize_model is original
"""
    subprocess.run([sys.executable, "-B", "-c", code], check=True)
