"""Staged private-binding obligations; not yet built or executed.

The Rust tests exercise the parser without Python. These tests cover the
buffer and ownership boundary after Root authorizes native integration.
Public Angle/reference parity belongs to the separate Python owner tests.
"""

import numpy as np
import pytest

from rastropy import _native


def _words(strings, width=32):
    return np.array(strings, dtype=f"U{width}").view(np.uint32).reshape(-1, width)


def test_component_order_dtype_and_signed_zero():
    result = _native.angle_sexagesimal_components(
        _words(["-0:00:00.000000", "+359:59:59.999999", "1 2 3.004"]), False
    )
    assert tuple(array.dtype for array in result) == tuple(
        np.dtype(dtype) for dtype in ("u1", "u2", "u1", "u4", "u4")
    )
    assert [array.tolist() for array in result] == [
        [1, 0, 0],
        [0, 359, 1],
        [0, 59, 2],
        [0, 59_999_999, 3004],
        [1_000_000, 1_000_000, 1000],
    ]


def test_mode_ranges_and_whole_batch_fallback():
    values = _words(["0:0:0", "24:0:0"])
    assert _native.angle_sexagesimal_components(values, True) is None
    assert _native.angle_sexagesimal_components(values, False) is not None
    values[1, 0] = ord("x")
    assert _native.angle_sexagesimal_components(values, False) is None


@pytest.mark.parametrize(
    "text",
    [
        "1:60:0",
        "1:2:60",
        "1:2:3.",
        "1:2:3.0000000",
        "1:2:3\0x",
        "−1:2:3",
        "1  2 3",
        "1:2 3",
        " 1:2:3",
        "1:2:3 ",
    ],
)
def test_unsupported_content_returns_none(text):
    assert _native.angle_sexagesimal_components(_words([text]), False) is None


def test_full_width_padding_empty_batch_and_resource_bounds():
    full = "0" * 27 + "1:2:3"
    assert len(full) == 32
    assert _native.angle_sexagesimal_components(_words([full]), False) is not None
    assert _native.angle_sexagesimal_components(_words(["1:2:3"], 33), False) is None
    assert _native.angle_sexagesimal_components(np.empty((0, 0), np.uint32), False) is None
    result = _native.angle_sexagesimal_components(np.empty((0, 1), np.uint32), False)
    assert all(array.shape == (0,) for array in result)
    # A four-MB valid buffer tests n preflight without a 128-MB source.
    assert (
        _native.angle_sexagesimal_components(
            np.empty((1_000_001, 1), dtype=np.uint32), False
        )
        is None
    )


@pytest.mark.parametrize(
    "values",
    [
        np.empty(5, dtype=np.uint32),
        np.empty((1, 1, 5), dtype=np.uint32),
        np.empty((1, 5), dtype=np.uint64),
        np.empty((1, 5), dtype=np.float32),
        np.asfortranarray(np.ones((2, 5), dtype=np.uint32)),
        np.ones((2, 10), dtype=np.uint32)[:, ::2],
        np.ndarray((2, 5), dtype=np.uint32, buffer=bytearray(41), offset=1),
    ],
)
def test_invalid_buffer_contract_raises_value_error(values):
    with pytest.raises(ValueError):
        _native.angle_sexagesimal_components(values, False)


def test_swapped_endian_is_rejected():
    opposite = ">u4" if np.little_endian else "<u4"
    swapped = _words(["1:2:3"]).astype(opposite)
    with pytest.raises(ValueError):
        _native.angle_sexagesimal_components(swapped, False)


def test_no_python_coercion_hooks_are_called():
    class Hooks:
        calls = []

        def __array__(self, *args, **kwargs):
            self.calls.append("array")
            raise AssertionError("coercion hook called")

        def __bool__(self):
            self.calls.append("bool")
            raise AssertionError("coercion hook called")

        def __iter__(self):
            self.calls.append("iter")
            raise AssertionError("coercion hook called")

    hooks = Hooks()
    with pytest.raises(ValueError):
        _native.angle_sexagesimal_components(hooks, False)
    with pytest.raises(ValueError):
        _native.angle_sexagesimal_components(_words(["1:2:3"]), hooks)
    assert hooks.calls == []


def test_read_only_input_and_independent_output_storage():
    values = _words(["-1:2:3.4", "5:6:7"])
    before = values.copy()
    values.flags.writeable = False
    result = _native.angle_sexagesimal_components(values, False)
    np.testing.assert_array_equal(values, before)
    for i, array in enumerate(result):
        assert array.flags.c_contiguous
        assert array.flags.aligned
        assert array.flags.writeable
        assert not np.shares_memory(array, values)
        for other in result[i + 1 :]:
            assert not np.shares_memory(array, other)
    result[1][0] = 99
    fresh = _native.angle_sexagesimal_components(values, False)
    assert fresh[1][0] == 1
    np.testing.assert_array_equal(values, before)
