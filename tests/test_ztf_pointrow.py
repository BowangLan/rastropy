"""Point ordinals: original184 control plus independent integer oracle."""

import hashlib
import random

import numpy as np
import pytest
import ztf_reference as reference
import ztf_streaming_fixtures as fixtures

from benchmarks import ztf as candidate

PATTERNS = [
    (1,),
    (4096,),
    (1, 4096, 1),
    (4096, 1, 4096),
    (1, 1, 1),
    (2, 3, 5, 7),
    (4096, 4096),
    (1, 2, 1, 2, 1),
]
FLAGS = ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]


def raw_state(batch):
    return [
        [
            None
            if buffer is None
            else {
                "bytes": buffer.size,
                "sha256": hashlib.sha256(memoryview(buffer)).hexdigest(),
                "mutable": buffer.is_mutable,
            }
            for buffer in batch.column(index).buffers()
        ]
        for index in range(batch.num_columns)
    ]


def make_batch(epochs, nonzero_offset):
    rows = []
    if nonzero_offset:
        rows.append(fixtures.object_row(11, times=tuple(float(i) for i in range(7))))
    for index, size in enumerate(epochs):
        times = tuple((-0.0 if i == 0 else np.nan if i == 1 else 1.5) for i in range(size))
        rows.append(fixtures.object_row(2**63 - 1 if index % 2 else 2**53 + 1, times=times))
    table = fixtures.pa.Table.from_pylist(rows, schema=fixtures.schema())
    batch = table.to_batches()[0]
    return batch.slice(1) if nonzero_offset else batch


def compare(batch, epochs):
    before = raw_state(batch)
    identity = {"device": 1, "inode": 2, "bytes": 3, "mtime_ns": 4, "ctime_ns": 5}
    group = {"row_group": 2}
    old = reference._batch(batch, group, 2**31 + 17, identity, fixtures.pa)
    new = candidate._batch(batch, group, 2**31 + 17, identity, fixtures.pa)
    assert old.metadata == new.metadata and old.arrays.keys() == new.arrays.keys()
    for name, expected in old.arrays.items():
        actual = new.arrays[name]
        assert type(actual) is type(expected) is np.ndarray
        assert actual.dtype == expected.dtype and actual.shape == expected.shape
        assert actual.strides == expected.strides
        assert tuple(actual.flags[key] for key in FLAGS) == tuple(
            expected.flags[key] for key in FLAGS
        )
        assert actual.tobytes() == expected.tobytes()
    point = new.arrays["point_row"]
    independent = np.asarray(
        [value for size in epochs for value in range(1, size + 1)], dtype=np.int32
    )
    assert point.tobytes() == independent.tobytes()
    assert point.flags.owndata and point.flags.writeable and point.base is None
    assert all(
        not np.shares_memory(point, array)
        for name, array in new.arrays.items()
        if name != "point_row"
    )
    retained = point.tobytes()
    del old, new
    assert point.tobytes() == retained and raw_state(batch) == before


@pytest.mark.parametrize("epochs", PATTERNS)
@pytest.mark.parametrize("nonzero_offset", [False, True])
def test_boundary_and_nonzero_list_offsets_match_original(epochs, nonzero_offset):
    batch = make_batch(epochs, nonzero_offset)
    offsets = batch.column(batch.schema.get_field_index("lightcurve")).field("hmjd").offsets
    assert offsets[0].as_py() == (7 if nonzero_offset else 0)
    compare(batch, epochs)


@pytest.mark.parametrize("seed", [0, 7, 2026, 65536])
def test_seeded_epoch_patterns_match_independent_ordinals(seed):
    rng = random.Random(seed)
    epochs = [rng.randint(1, 128) for _ in range(64)]
    epochs[17] = 4096
    epochs[31] = 1
    compare(make_batch(epochs, True), epochs)


def test_cumsum_actually_uses_owned_output_as_input_and_out(monkeypatch):
    original = candidate.np.cumsum
    calls = []

    def observed(array, *args, **kwargs):
        result = original(array, *args, **kwargs)
        calls.append((array, kwargs["out"], kwargs["dtype"], result))
        return result

    batch = make_batch((1, 4096, 1), True)
    monkeypatch.setattr(candidate.np, "cumsum", observed)
    out = candidate._batch(batch, {"row_group": 0}, 1, {}, fixtures.pa)
    assert len(calls) == 1
    array, target, dtype, returned = calls[0]
    assert array is target is returned is out.arrays["point_row"]
    assert dtype is np.int32 and array.flags.owndata and array.base is None
    assert array.tolist() == [1, *range(1, 4097), 1]
