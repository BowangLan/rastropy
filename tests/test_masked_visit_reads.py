"""Differentials for retained visit positions, scalar selection and state."""

import os
import sys
import warnings

import numpy as np
import pytest
from astropy.stats import mad_std, median_absolute_deviation, sigma_clipped_stats
from astropy.table import MaskedColumn, Table

from rastropy import _native, capture_dispatch, use_backend
from rastropy.table import lightcurve as lc

pa = pytest.importorskip("pyarrow")
from test_table_lightcurve import PINNED, build, generate, probe, reference  # noqa: E402

NATIVE = (
    sys.byteorder == "little"
    and hasattr(os, "preadv")
    and pa.__version__ == "23.0.0"
    and _native.short_stack_fp_supported()
)


def compare(path, data, minimum, limit, fast):
    ids, sizes, t, mag, err, flags = data
    observed_ids, counts, bits, missing = [], [], [], []
    good = pos = 0
    for key, n in zip(ids[:limit], sizes[:limit], strict=True):
        valid = [
            flags[i] == 0
            and np.isfinite(t[i])
            and np.isfinite(mag[i])
            and np.isfinite(err[i])
            and err[i] > 0
            for i in range(pos, pos + n)
        ]
        count = sum(valid)
        good += count
        if count >= minimum:
            observed_ids.append(key)
            counts.append(n)
            bits.extend(mag[pos : pos + n].view("u4"))
            missing.extend(not flag for flag in valid)
        pos += n
    for backend in ("auto", "astropy"):
        with use_backend(backend), capture_dispatch() as calls, warnings.catch_warnings() as _:
            warnings.simplefilter("error")
            c = lc.read_lightcurves(path, masked=True, minimum=minimum, limit=limit)
        v = c.values
        assert type(v) is np.ma.MaskedArray and not v.hardmask
        assert c[3:] == (pos, good)
        assert c.ids.dtype == c.counts.dtype == np.int64
        assert v.dtype == np.float32 and v.mask.dtype == np.bool_
        np.testing.assert_array_equal(c.ids, np.asarray(observed_ids, "i8"))
        np.testing.assert_array_equal(c.counts, np.asarray(counts, "i8"))
        np.testing.assert_array_equal(v.data.view("u4"), np.asarray(bits, "u4"))
        np.testing.assert_array_equal(v.mask, np.asarray(missing, bool))
        assert all(x.flags.writeable and x.flags.c_contiguous for x in (c.ids, c.counts, v, v.mask))
        if NATIVE and pos:
            expected = "rust" if fast and backend == "auto" else "pyarrow"
            assert set(calls) == {("table.read_lightcurves", expected, "masked")}
        elif not pos:
            assert not calls
        t2 = c.to_table(unit="mag", description="observed", column_meta={"band": ["g"]})
        col = t2["mag"]
        assert type(t2) is Table and type(col) is MaskedColumn and col.unit == "mag"
        assert col.description == "observed" and col.meta["band"] == ["g"]
        assert col.mask.tobytes() == v.mask.tobytes()
        assert np.asarray(col).tobytes() == v.data.tobytes()
        assert not np.shares_memory(col, v) and not np.shares_memory(col.mask, v.mask)
        np.testing.assert_array_equal(t2["objectid"], np.repeat(c.ids, c.counts))


@pytest.mark.parametrize("limit", [None, 0, 1, 4, 5, 8, 12])
@pytest.mark.parametrize("minimum", [1, 3, 17, 100, 211])
@pytest.mark.parametrize("encoding", ["dictionary", "plain", "gzip", "v2"])
def test_quality_mask_and_prefix(tmp_path, minimum, limit, encoding):
    p = tmp_path / "example.parquet"
    data = build(
        p,
        use_dictionary=encoding != "plain",
        compression="gzip" if encoding == "gzip" else "snappy",
        data_page_version="2.0" if encoding == "v2" else "1.0",
    )
    compare(p, data, minimum, limit, encoding in ("plain", "dictionary"))


@pytest.mark.parametrize("issue", ["offset", "null", "ids", "parent", "empty"])
def test_empty_and_invalid_lists(tmp_path, issue):
    path = tmp_path / "invalid.parquet"
    data = build(path, issue=issue)
    if issue == "empty":
        compare(path, data, 1, 4, False)
        return
    failures = []
    for backend in ("auto", "astropy"):
        with use_backend(backend), pytest.raises(ValueError) as error:
            lc.read_lightcurves(path, masked=True)
        failures.append((type(error.value), str(error.value)))
    assert failures[0] == failures[1]


@pytest.mark.parametrize("mode", ["size", "no_preadv", "read_error", "binding"])
def test_arrow_decline(tmp_path, monkeypatch, mode):
    path = tmp_path / "fallback.parquet"
    data = build(path)
    if mode == "size":
        monkeypatch.setattr(lc, "_MAX_BATCH", 1)
    if mode == "no_preadv":
        monkeypatch.delattr(os, "preadv", raising=False)
    if mode == "read_error":

        def fail(*args):
            raise OSError("positional read")

        monkeypatch.setattr(os, "preadv", fail, raising=False)
    if mode == "binding":
        monkeypatch.setattr(_native, "parquet_masked_visits", None)
    compare(path, data, 3, None, False)


@pytest.mark.parametrize("n,duplicate", [(127, False), (128, False), (158, True)])
@pytest.mark.parametrize(
    "fn",
    [np.std, np.var, mad_std, median_absolute_deviation, sigma_clipped_stats, np.median, np.ma.std],
)
def test_masked_packed_aggregation(n, duplicate, fn):
    c = generate(n, duplicate)
    mask = np.arange(len(c.values)) % 3 == 0
    mask[c.counts.cumsum() - 1] = False
    c = c._replace(values=np.ma.MaskedArray(c.values, mask=mask))
    kw = dict(
        identifier="star",
        value="flux",
        meta={"origin": {"list": [2]}},
        unit="Jy",
        description="Flux",
        format=".5f",
    )
    before = (c.values.data.tobytes(), c.values.mask.tobytes())
    expected = probe(lambda: reference(c, fn, kw))
    with capture_dispatch() as calls:
        new = probe(lambda: c.aggregate(fn, **kw))
    assert new == expected
    assert before == (c.values.data.tobytes(), c.values.mask.tobytes())
    if PINNED:
        native = n >= 128 and not duplicate and fn not in (np.median, np.ma.std)
        assert any(k[1] == "rust" for k in calls) == native


def test_re_read_no_buffer_reuse_and_invalid_state(tmp_path):
    p = tmp_path / "custom.parquet"
    build(p, renamed=True)
    kw = dict(
        identifier="source",
        count="size",
        group="lc",
        time="epoch",
        value="flux",
        error="err",
        flags="mask",
        masked=True,
    )
    a = lc.read_lightcurves(p, **kw)
    b = lc.read_lightcurves(p, **kw)
    a.values.mask[:] = True
    a.values.data.fill(-99)
    assert b.values.count() > 0 and not np.any(b.values.data == -99)
    with pytest.raises(TypeError, match="masked must be a bool"):
        lc.read_lightcurves(p, masked=1)
    b.values.harden_mask()
    for action in (b.to_table, lambda: b.aggregate(np.std)):
        with pytest.raises(ValueError, match="soft boolean"):
            action()
