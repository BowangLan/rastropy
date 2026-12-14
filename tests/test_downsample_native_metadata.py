"""Metadata-bearing buffers are rejected before native processing."""

import numpy as np
import pytest

from rastropy import _native


@pytest.mark.parametrize("position", [0, 1, 2])
def test_gap_rejects_dtype_metadata_without_changing_inputs(position):
    arrays = [
        np.ones(16, dtype=np.bool_),
        np.array([2, 8], dtype=np.intp),
        np.array([4, 10], dtype=np.intp),
    ]
    selected = arrays[position]
    arrays[position] = selected.view(np.dtype(selected.dtype, metadata={"unit": "tag"}))
    before = [array.tobytes() for array in arrays]
    with pytest.raises(ValueError, match="metadata"):
        _native.downsample_gap_keep(*arrays)
    assert before == [array.tobytes() for array in arrays]


@pytest.mark.parametrize("position", [0, 1])
def test_index_rejects_dtype_metadata_without_changing_inputs(position):
    arrays = [np.arange(16, dtype=np.intp), np.arange(15, -1, -1, dtype=np.intp)]
    arrays[position] = arrays[position].view(np.dtype(np.intp, metadata={"unit": "tag"}))
    before = [array.tobytes() for array in arrays]
    with pytest.raises(ValueError, match="metadata"):
        _native.index_dense_relabel(*arrays)
    assert before == [array.tobytes() for array in arrays]
