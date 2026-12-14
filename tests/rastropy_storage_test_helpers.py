"""Compare observations, without treating NumPy headers as ownership proofs."""

import warnings
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest
from rastropy_test_identity import PACKAGE_ROOT, assert_runtime_identity

from rastropy import stats, time, use_backend


@pytest.fixture(autouse=True)
def storage_runtime(monkeypatch):
    """Use normal package imports and the repository's portable identity guard."""
    assert_runtime_identity()
    for module, relative in (
        (stats, "stats/__init__.py"),
        (time, "time/__init__.py"),
        (import_module("rastropy.stats._histogram"), "stats/_histogram.py"),
    ):
        assert Path(module.__file__).resolve() == PACKAGE_ROOT / relative
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with use_backend("auto"), np.errstate(under="ignore"):
        yield
    assert_runtime_identity()


FLAGS = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")


def layout(array):
    return (
        type(array),
        array.dtype,
        array.dtype.metadata,
        array.shape,
        array.strides,
        tuple(bool(array.flags[key]) for key in FLAGS),
    )


def base_chain(array):
    chain = []
    seen = set()
    while isinstance(array, np.ndarray):
        assert id(array) not in seen
        seen.add(id(array))
        chain.append(layout(array))
        array = array.base
    return tuple(chain), type(array)


def snapshot(array):
    return layout(array), base_chain(array), np.asarray(array).tobytes(order="C")


def same_array(actual, expected, *, bases=True):
    assert layout(actual) == layout(expected)
    assert np.asarray(actual).tobytes(order="C") == np.asarray(expected).tobytes(order="C")
    if bases:
        assert base_chain(actual) == base_chain(expected)


def outcome(function):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value, error = function(), None
        except Exception as exc:
            value, error = None, (type(exc), str(exc))
    return value, error, [(item.category, str(item.message)) for item in caught]


def resize_outcome(array):
    return outcome(lambda: array.resize((array.size + 1,), refcheck=False))[1]


def backend_count(routes, operation, backend):
    return sum(
        count
        for (name, selected, _), count in routes.items()
        if name == operation and selected == backend
    )
