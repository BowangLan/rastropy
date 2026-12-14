"""Source-only prospective parity and early-decode-boundary regressions."""

import hashlib

import numpy as np
import pytest
import ztf_reference as reference
import ztf_streaming_fixtures as fixtures

from benchmarks import ztf as candidate


@pytest.mark.parametrize("batch_objects", [1, 2, 3, 8192])
def test_bounded_full_stream_keeps_every_raw_slot_and_bit_from_default(tmp_path, batch_objects):
    rows = [
        fixtures.object_row(2**53 + 1, times=(1, 1, -0.0)),
        fixtures.object_row(2**63 - 1, times=(2, np.nan), catflags=[0, 1]),
        fixtures.object_row(17, times=(3,), magerr=[-1]),
        fixtures.object_row(17, times=(4, 5, 6, 7)),
        fixtures.object_row(18, times=(8,)),
        fixtures.object_row(19, times=(9, 10)),
        fixtures.object_row(20, times=(11,)),
    ]
    path = fixtures.parquet(tmp_path, rows=rows, row_group_size=4)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    default = list(candidate.iter_ztf_batches(path))
    bounded = list(candidate.iter_ztf_batches(path, batch_objects=batch_objects))
    layout = candidate.ztf_layout(path)
    assert sum(batch.metadata["object_rows"] for batch in bounded) == len(rows)
    assert sum(batch.metadata["raw_observations"] for batch in bounded) == 14
    assert sum(batch.metadata["valid_observations"] for batch in bounded) == 12
    assert {batch.metadata["row_group"] for batch in bounded} == set(layout["row_groups"])
    assert all(batch.metadata["object_rows"] <= batch_objects for batch in bounded)
    for name in default[0].arrays:
        expected = np.concatenate([batch.arrays[name] for batch in default])
        actual = np.concatenate([batch.arrays[name] for batch in bounded])
        assert actual.dtype == expected.dtype and actual.shape == expected.shape
        assert actual.tobytes() == expected.tobytes()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("batch_objects", [1, 2, 3, 65536])
@pytest.mark.parametrize("row_group_size", [2, 4])
def test_real_arrow_batch_partition_metadata_raw_bits_and_lifetimes_match_old(
    tmp_path, batch_objects, row_group_size
):
    rows = [
        fixtures.object_row(2**53 + 1, times=(1, 1, -0.0)),
        fixtures.object_row(2**63 - 1, times=(2, np.nan)),
        fixtures.object_row(17, times=(3,)),
        fixtures.object_row(17, times=(4, 5, 6, 7)),
    ]
    path = fixtures.parquet(tmp_path, rows=rows, row_group_size=row_group_size)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    old = list(reference.iter_ztf_batches(path, batch_objects=batch_objects))
    new = list(candidate.iter_ztf_batches(path, batch_objects=batch_objects))
    assert [x.metadata for x in new] == [x.metadata for x in old]
    assert len(old) == len(new)
    for a, b in zip(old, new):
        assert a.arrays.keys() == b.arrays.keys()
        for name in a.arrays:
            x, y = a.arrays[name], b.arrays[name]
            assert type(x) is type(y) is np.ndarray
            assert x.dtype == y.dtype and x.shape == y.shape and x.strides == y.strides
            assert x.tobytes() == y.tobytes()
            assert tuple(
                x.flags[k]
                for k in ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]
            ) == tuple(
                y.flags[k]
                for k in ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]
            )
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def proxy_factory(monkeypatch, iterator):
    original = candidate._parquet

    class Proxy:
        def __init__(self, source):
            self.source = source

        def __enter__(self):
            self.source.__enter__()
            return self

        def __exit__(self, *args):
            return self.source.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.source, name)

        def iter_batches(self, **kwargs):
            return iterator(self.source, kwargs)

        def read_row_group(self, *args, **kwargs):
            pytest.fail("candidate materialized a whole row group")

    monkeypatch.setattr(candidate, "_parquet", lambda *args: Proxy(original(*args)))


def test_streams_all_columns_and_no_whole_table_decode(tmp_path, monkeypatch):
    path = fixtures.parquet(tmp_path)
    calls = []

    def iterator(source, kwargs):
        calls.append(kwargs)
        return source.iter_batches(**kwargs)

    proxy_factory(monkeypatch, iterator)
    result = list(candidate.iter_ztf_batches(path, batch_objects=1))
    assert sum(len(x.arrays["hmjd"]) for x in result) == 6
    assert [x["row_groups"] for x in calls] == [[0], [0], [1], [1]]
    assert all(x["batch_size"] == 1 and x["use_threads"] is False for x in calls)
    assert all(x["columns"] == [*candidate._SCALAR_DTYPES, "lightcurve"] for x in calls)


@pytest.mark.parametrize("failure", ["truncated_rows", "late_decode_error"])
def test_complete_decode_and_row_count_fail_before_any_flatten_or_yield(
    tmp_path, monkeypatch, failure
):
    path = fixtures.parquet(tmp_path)
    attempts = []

    def iterator(source, kwargs):
        attempts.append(kwargs)
        raw = source.iter_batches(**kwargs)
        try:
            yield next(raw)
            if failure == "late_decode_error":
                raise OSError("late decoder sentinel")
            # Deliberately omit remaining rows of the valid two-object group.
        finally:
            raw.close()

    proxy_factory(monkeypatch, iterator)

    def forbidden(*args, **kwargs):
        pytest.fail("flatten/yield occurred before complete group decode validation")

    monkeypatch.setattr(candidate, "_batch", forbidden)
    expected = ValueError if failure == "truncated_rows" else OSError
    with pytest.raises(expected, match="row count|late decoder sentinel"):
        next(candidate.iter_ztf_batches(path, batch_objects=1))
    assert len(attempts) == 1


@pytest.mark.parametrize("failure", ["missing_statistics", "observation_limit"])
def test_metadata_failure_still_precedes_stream_payload_entry(tmp_path, monkeypatch, failure):
    path = fixtures.parquet(tmp_path, write_statistics=failure != "missing_statistics")
    if failure == "observation_limit":
        monkeypatch.setattr(candidate, "MAX_ROW_GROUP_OBSERVATIONS", 4)

    def forbidden(*args, **kwargs):
        pytest.fail("metadata failure entered streaming payload decoder")

    monkeypatch.setattr(fixtures.pq.ParquetFile, "iter_batches", forbidden)
    with pytest.raises(ValueError, match="statistics|observation limit"):
        list(candidate.iter_ztf_batches(path))


@pytest.mark.parametrize("requested", [3, 65536])
def test_physical_piece_boundaries_preserve_public_batches_and_retained_values(
    tmp_path, monkeypatch, requested
):
    # Force both cross-piece concatenation and slicing of a physical piece.
    monkeypatch.setattr(candidate, "_MAX_DECODE_OBJECTS", 2)
    rows = [
        fixtures.object_row(2**53 + 1, times=(1, 1, -0.0)),
        fixtures.object_row(2**63 - 1, times=(2, np.nan)),
        fixtures.object_row(17, times=(3,)),
        fixtures.object_row(17, times=(4, 5, 6, 7)),
        fixtures.object_row(18, times=(8,)),
        fixtures.object_row(19, times=(9, 10)),
        fixtures.object_row(20, times=(11,)),
    ]
    path = fixtures.parquet(tmp_path, rows=rows, row_group_size=7)
    old = list(reference.iter_ztf_batches(path, batch_objects=requested))
    new = list(candidate.iter_ztf_batches(path, batch_objects=requested))
    assert len(new) == len(old)
    assert [batch.metadata for batch in new] == [batch.metadata for batch in old]
    for left, right in zip(old, new):
        assert left.arrays.keys() == right.arrays.keys()
        for name, expected in left.arrays.items():
            actual = right.arrays[name]
            assert actual.dtype == expected.dtype
            assert actual.shape == expected.shape and actual.strides == expected.strides
            assert actual.tobytes() == expected.tobytes()
            assert tuple(
                actual.flags[key]
                for key in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
            ) == tuple(
                expected.flags[key]
                for key in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
            )
