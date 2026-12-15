"""Keep per-group Astropy semantics across native snapshot boundaries."""

import numpy as np
import pytest
from astropy.table import MaskedColumn
from test_grouped_sigma import NATIVE

from rastropy import _native
from rastropy.table import grouped


@NATIVE
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("name", ["std", "var", "mad", "median", "mean", "sum", "min", "max"])
@pytest.mark.parametrize("rows,groups", [(7, 7), (13, 3), (11, 1), (50, 4)])
def test_complete_groups_match_one_native_snapshot(dtype, name, rows, groups):
    sizes = np.array([1, 2, 4, 7, 3, 1, 6, 2, 5, 1], dtype=np.intp)
    edges = np.r_[0, sizes.cumsum()]
    mag = np.random.default_rng(274).uniform(1, 4, edges[-1]).astype(dtype)
    mask = (np.arange(mag.size) % 3 == 1).astype(np.uint8)
    mask[edges[:-1]] = 0
    mag[mask == 1] = np.nan
    for array in (mag, mask, edges):
        array.flags.writeable = False
    expected = _native.segmented_masked_reduce(mag, edges[:-1], mask, name)
    actual = grouped._masked_batches(mag, edges, mask, name, rows, groups)
    assert expected is not None and actual is not None
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.tobytes() == expected.tobytes()


def test_decline_in_last_block_discards_the_whole_result():
    mag = np.arange(1, 14, dtype="f4")
    mask = np.zeros(len(mag), dtype=np.uint8)
    edges = np.array([0, 4, 8, 10, 13], np.intp)
    assert grouped._masked_batches(mag, edges, mask, "mean", 3, 1) is None
    mask[10:] = 1
    assert grouped._masked_batches(mag, edges, mask, "mean", 4, 2) is None
    # Size checks happen before any snapshot or arithmetic.
    huge = np.broadcast_to(np.float32(1), (32_000_001,))
    assert grouped._masked_batches(huge, edges, mask, "mean") is None
    many = np.broadcast_to(np.intp(0), (4_000_002,))
    assert grouped._masked_batches(mag, many, mask, "mean") is None


@NATIVE
def test_real_row_limit_preserves_position_and_late_failure(monkeypatch):
    # The last complete group before the cap ends at 9,998,336.
    n = 10_000_001
    edges = np.r_[np.arange(0, n, 4096, dtype=np.intp), n]
    values = np.resize(np.array([16, 17, 19, 24, 30, 12, 1], "f4"), n)
    mask = np.zeros(n, bool)
    mask[1::11] = True
    col = MaskedColumn(values, mask=mask, copy=False)
    expected = np.array([np.std(col[i:j]) for i, j in zip(edges[:-1], edges[1:], strict=True)])
    blocks = []
    native = _native.segmented_masked_reduce

    def probe(data, starts, flags, operation):
        blocks.append((len(data), len(starts)))
        assert starts[0] == 0 and len(data) == len(flags)
        return native(data, starts, flags, operation)

    monkeypatch.setattr(_native, "segmented_masked_reduce", probe)
    got = grouped._reduce_column(col, edges, "std")
    assert blocks == [(9_998_336, 2441), (1665, 1)]
    assert type(got) is MaskedColumn and got.dtype == expected.dtype
    assert np.asarray(got).tobytes() == expected.tobytes() and not got.mask.any()
    col.mask[edges[-2] :] = True
    assert grouped._reduce_column(col, edges, "std") is None
    assert blocks[:2] == blocks[2:]
