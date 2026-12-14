"""Compare the observable index-buffer layout and alias behavior with Astropy."""

import numpy as np
import pytest

import rastropy as r
from rastropy.table import QTable, Table


def layout(array):
    if type(array) is not np.ndarray:
        return {"type": (type(array).__module__, type(array).__qualname__)}
    return {
        "type": (type(array).__module__, type(array).__qualname__),
        "dtype": array.dtype.str,
        "shape": array.shape,
        "strides": array.strides,
        "flags": {
            name: array.flags[name]
            for name in ("OWNDATA", "WRITEABLE", "ALIGNED", "C_CONTIGUOUS", "F_CONTIGUOUS")
        },
        "base": None if array.base is None else layout(array.base),
    }


@pytest.mark.parametrize("table_class", [Table, QTable])
@pytest.mark.parametrize("key_kind", ["signed", "unsigned", "multi"])
@pytest.mark.parametrize("shuffled", [False, True])
def test_group_indices_match_reference_storage_and_base_mutations(table_class, key_kind, shuffled):
    ids = np.repeat(np.arange(256), 32)
    if shuffled:
        ids = ids[np.random.default_rng(901).permutation(ids.size)]
    columns = {"id": ids.astype("i8"), "flux": np.arange(ids.size, dtype="f8")}
    keys = ["id"]
    if key_kind == "unsigned":
        columns["id"] = ids.astype("u8") + np.uint64(1 << 63)
    elif key_kind == "multi":
        columns["band"] = (ids % 2).astype(bool)
        keys.append("band")
    source = table_class(columns)
    with r.use_backend("astropy"):
        expected = source.group_by(keys)
    with r.capture_dispatch() as routes:
        actual = source.group_by(keys)
    assert any(op == "table.group_by" and backend == "rust" for op, backend, _ in routes)
    reference = vars(expected)["_groups"]._indices
    candidate = vars(actual)["_groups"]._indices
    np.testing.assert_array_equal(candidate, reference)
    assert layout(candidate) == layout(reference)

    for output, indices in ((expected, reference), (actual, candidate)):
        assert output.groups.indices is indices
        before = indices.copy()
        indices.base[1, 0] += 1
        assert indices[1] == before[1] + 1
        indices.setflags(write=False)
        with pytest.raises(ValueError):
            indices[1] = 0
        # A readonly view still observes writes through its writable base.
        indices.base[1, 0] -= 1
        np.testing.assert_array_equal(indices, before)
        with pytest.raises(ValueError, match="does not own its data"):
            indices.resize(indices.size + 1, refcheck=False)
    assert layout(candidate) == layout(reference)
