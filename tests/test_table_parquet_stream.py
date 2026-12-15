"""Differentials for visit filters applied to encoded Parquet pages."""

import os
import sys
import warnings

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from rastropy import _native, capture_dispatch, use_backend
from rastropy.table import lightcurve as lc
from rastropy.table._parquet import _chunk, _footer

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
pytestmark = pytest.mark.skipif(
    sys.byteorder != "little" or not hasattr(os, "preadv") or pa.__version__ != "23.0.0",
    reason="requires positional reads and the supported Arrow schema",
)
FIELDS = ["hmjd", "mag", "magerr", "catflags"]


def write(
    path,
    lengths,
    *,
    codec="snappy",
    dictionary=True,
    seed=249,
    group=100,
    invalid=None,
    level=128,
    batch_size=32,
):
    rng = np.random.default_rng(seed)
    offsets = np.r_[0, lengths.cumsum()].astype("i4")
    n = int(offsets[-1])
    t = rng.uniform(55200.0, 56000.0, n)
    mag = rng.normal(17, 3, n).astype("f4")
    err = rng.uniform(0.02, 0.15, n).astype("f4")
    flags = rng.choice([0, 0, 0, 0, 1, 16, -1], n).astype("i4")
    # Include both special IEEE patterns and ordinary values. Some subnormals
    # must be retained in the packed result, even if a reducer would decline.
    for a, patterns in (
        (t, [0x7FF0000000000001, 0x7FF8000000000001, 0xFFF0000000000000, 1, 0x8000000000000000]),
        (mag, [0x7F800001, 0x7FC00002, 0xFF800000, 0x80000000, 0, 1, 0x80000001]),
        (
            err,
            [
                0x80000000,
                0,
                1,
                0x80000001,
                0x007FFFFF,
                0x7F7FFFFF,
                0x7F800000,
                0xFF800000,
                0xFF800008,
            ],
        ),
    ):
        spots = rng.choice(n, min(len(patterns), n), replace=False)
        a.view("u" + str(a.itemsize))[spots] = patterns[: len(spots)]
        flags[spots] = 0
    ids = (np.arange(len(lengths), dtype="i8") % 7) - 2
    cols = []
    for i, a in enumerate([t, mag, err, flags]):
        off = offsets.copy()
        if invalid == "offset" and i == 1:
            off[-2] -= 1
        masked = (np.arange(n) == n - 1) if invalid == "null" and i == 2 else None
        cols.append(pa.ListArray.from_arrays(pa.array(off), pa.array(a, mask=masked)))
    table = pa.table(
        {
            "objectid": ids,
            "nepochs": lengths,
            "lightcurve": pa.StructArray.from_arrays(cols, names=FIELDS),
        }
    )
    pq.write_table(
        table,
        path,
        use_dictionary=dictionary,
        compression=codec,
        data_page_size=level,
        write_batch_size=batch_size,
        row_group_size=group,
        dictionary_pagesize_limit=512,
    )
    return ids, t, mag, err, flags


def check(path, arrays, lengths, minimum, limit, *, require_stream=True, masked=False):
    ids, t, mag, err, flags = arrays
    n = int(lengths[:limit].sum())
    good = (np.isfinite(t) & np.isfinite(mag) & np.isfinite(err) & (err > 0) & (flags == 0))[:n]
    sums = np.zeros(len(lengths[:limit]), dtype="i8")
    np.add.at(sums, np.repeat(np.arange(len(sums)), lengths[:limit]), good)
    keep = sums >= minimum
    retained = np.repeat(keep, lengths[:limit])
    expected = (
        ids[:limit][keep],
        lengths[:limit][keep] if masked else sums[keep],
        mag[:n][retained if masked else good & retained],
    )
    for backend in ("astropy", "auto"):
        with (
            use_backend(backend),
            capture_dispatch() as calls,
            warnings.catch_warnings(record=True) as w,
        ):
            warnings.simplefilter("always")
            values = lc.read_lightcurves(path, limit=limit, minimum=minimum, masked=masked)
        assert not w
        if require_stream and _native.short_stack_fp_supported() and n:
            assert {k[1] for k in calls} == ({"rust"} if backend == "auto" else {"pyarrow"})
        assert values[3:] == (n, int(good.sum()))
        if masked:
            assert type(values.values) is np.ma.MaskedArray
            assert values.values.mask.tobytes() == (~good[retained]).tobytes()
        for x, y in zip(values[:3], expected, strict=True):
            assert x.dtype == y.dtype and x.shape == y.shape
            assert x.flags.writeable and x.flags.c_contiguous
            assert np.asarray(x).tobytes() == y.tobytes()
        assert all(not np.shares_memory(x, y) for x in values[:3] for y in values[:3] if x is not y)
    return values


@pytest.mark.parametrize("codec", ["NONE", "snappy"])
@pytest.mark.parametrize(
    "dictionary",
    [False, True, ["lightcurve.hmjd.list.element", "lightcurve.catflags.list.element"]],
)
@pytest.mark.parametrize("limit", [1, 4, 6, 12, None])
@pytest.mark.parametrize("minimum", [1, 17, 1024, 20000])
@pytest.mark.parametrize("masked", [False, True])
def test_cross_page_and_group_boundaries(tmp_path, codec, dictionary, limit, minimum, masked):
    path = tmp_path / "mixed.parquet"
    lengths = np.array(
        [1, 23, 75, 8129, 1, 12004, 9, 21, 121, 547, 8111, 1, 1, 99, 100], dtype="i8"
    )
    check(
        path,
        write(path, lengths, dictionary=dictionary, codec=codec, group=5),
        lengths,
        minimum,
        limit,
        masked=masked,
    )


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    st.lists(st.integers(1, 320), min_size=1, max_size=24),
    st.integers(0, 2**32 - 1),
    st.integers(1, 301),
    st.integers(0, 25),
    st.booleans(),
    st.integers(1, 512),
)
def test_generated_streams(tmp_path, sizes, seed, minimum, limit, dictionary, batch):
    # Each example overwrites its entire file.
    path = tmp_path / "generated.parquet"
    lengths = np.asarray(sizes, dtype="i8")
    data = write(path, lengths, dictionary=dictionary, group=7, batch_size=batch, seed=seed)
    check(path, data, lengths, minimum, limit)
    check(path, data, lengths, minimum, limit, masked=True)


def inputs(path, lengths):
    with open(path, "rb") as f, pq.ParquetFile(f) as reader:
        group = reader.metadata.row_group(0)
        specs = [
            _chunk(_footer(f), reader, group, i, k, True)
            for i, k in enumerate(("double", "float", "float", "int32"), start=2)
        ]
        assert all(c.count == sum(lengths) for c in specs)
        return lc._ReadBuffer().read(f.fileno(), specs, sum(c.nbytes for c in specs))


@pytest.mark.parametrize("bad", ["truncated", "trailing", "codec", "def", "size", "strided"])
@pytest.mark.parametrize("field", range(4))
def test_failed_admission_cannot_leak_a_prefix(tmp_path, bad, field):
    path = tmp_path / "native.parquet"
    lengths = np.array([17, 201, 339, 1, 2837], dtype="i8")
    write(path, lengths)
    batch = inputs(path, lengths)
    assert _native.parquet_visits(lengths, 2, 5, batch) is not None
    assert _native.parquet_masked_visits(lengths, 2, 5, batch) is not None
    parts = list(batch[field])
    if bad == "truncated":
        parts[0] = parts[0][:-1]
    if bad == "trailing":
        parts[0] = np.r_[parts[0], np.uint8(0)]
    if bad == "codec":
        parts[1] = not parts[1]
    if bad == "def":
        parts[2] = 0
    if bad == "size":
        parts[3] += 1
    if bad == "strided":
        parts[0] = parts[0][::2]
    batch[field] = tuple(parts)
    if bad == "strided":
        with pytest.raises(ValueError, match="contiguous"):
            _native.parquet_visits(lengths, 2, 5, batch)
        with pytest.raises(ValueError, match="contiguous"):
            _native.parquet_masked_visits(lengths, 2, 5, batch)
    else:
        assert _native.parquet_visits(lengths, 2, 5, batch) is None
        assert _native.parquet_masked_visits(lengths, 2, 5, batch) is None


@pytest.mark.parametrize("issue", ["null", "offset"])
def test_validate_remaining_pages_even_with_limit(tmp_path, issue):
    path = tmp_path / "tail.parquet"
    lengths = np.array([9, 12, 5191, 9], dtype="i8")
    data = write(path, lengths, invalid=issue)
    if issue == "offset":
        assert _native.parquet_visits(lengths, 1, 1, inputs(path, lengths)) is None
    with capture_dispatch() as hits:
        out = lc.read_lightcurves(path, limit=1)
    assert hits == {("table.read_lightcurves", "pyarrow", ""): 1}
    assert out.raw_visits == 9
    check(path, data, lengths, 1, 1, require_stream=False)
    errors = []
    for backend in ("auto", "astropy"):
        with use_backend(backend), pytest.raises(ValueError) as exc:
            lc.read_lightcurves(path)
        errors.append((type(exc.value), str(exc.value)))
    assert errors[0] == errors[1]


@pytest.mark.parametrize("mode", ["short", "missing", "oversize", "changed", "oserror"])
def test_buffer_decline_and_result_ownership(tmp_path, monkeypatch, mode):
    path = tmp_path / "buffer.parquet"
    lengths = np.array([7, 9071, 9, 21, 8, 44, 1, 101, 667], dtype="i8")
    data = write(path, lengths, group=2)
    held = []
    original = os.preadv

    def read(fd, buffers, offset):
        held.extend(buffers)
        if mode == "oserror":
            raise OSError("unsupported")
        return original(fd, buffers, offset) - int(mode == "short")

    monkeypatch.setattr(os, "preadv", read)
    if mode == "missing":
        monkeypatch.delattr(os, "preadv")
    if mode == "oversize":
        monkeypatch.setattr(lc, "_MAX_BATCH", 1)
    if mode == "changed":
        monkeypatch.setattr(_native, "parquet_visits", None)
    result = check(path, data, lengths, 1, None, require_stream=False)
    saved = [a.tobytes() for a in result[:3]]
    for b in held:
        b[:] = 0
    assert saved == [a.tobytes() for a in result[:3]]
    assert bool(held) == (mode in ("short", "oserror") and _native.short_stack_fp_supported())


@pytest.mark.parametrize(
    "case", ["negative", "zero", "overflow", "offset", "prefix", "minimum", "empty", "low", "high"]
)
def test_reject_invalid_lengths_and_bounds(tmp_path, case):
    path = tmp_path / "lengths.parquet"
    lengths = np.array([1, 4, 99, 100, 5021, 3], dtype="i8")
    write(path, lengths)
    columns = inputs(path, lengths)
    prefix = 2
    minimum = 1
    if case == "negative":
        lengths[2] = -1
    if case == "zero":
        lengths[3] = 0
    if case == "overflow":
        lengths[-1] = np.iinfo(np.int64).max
    if case == "offset":
        lengths[-2:] += [-1, 1]
    if case == "prefix":
        prefix = len(lengths) + 1
    if case == "minimum":
        minimum = 0
    if case == "empty":
        lengths = lengths[:0]
    if case == "low":
        lengths[-1] -= 1
    if case == "high":
        lengths[-1] += 1
    assert _native.parquet_visits(lengths, prefix, minimum, columns) is None
    assert _native.parquet_masked_visits(lengths, prefix, minimum, columns) is None


def test_cross_group_reuse_is_private(tmp_path, monkeypatch):
    path = tmp_path / "reuse.parquet"
    lengths = np.full(39, 600, dtype="i8")
    data = write(path, lengths, group=3)
    held = []
    original = os.preadv

    def read(fd, buffers, offset):
        held.append(buffers[0])
        return original(fd, buffers, offset)

    monkeypatch.setattr(os, "preadv", read)
    a = check(path, data, lengths, 1, None)
    if _native.short_stack_fp_supported():
        assert len(held) == 13 * 4 and len({id(v.base) for v in held}) < 13
        assert all(not np.shares_memory(x, y) for x in held for y in a[:3])
    before = [v.tobytes() for v in a[:3]]
    for b in held:
        b.fill(255)
    b = check(path, data, lengths, 1, None)
    assert before == [v.tobytes() for v in a[:3]] == [v.tobytes() for v in b[:3]]
    assert all(not np.shares_memory(x, y) for x, y in zip(a[:3], b[:3], strict=True))
