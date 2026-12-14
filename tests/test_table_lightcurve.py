"""Cross-check the optional packed reader and summary with Arrow and original Tables."""

import pickle
import warnings

import astropy
import numpy as np
import pytest
from astropy.stats import mad_std, median_absolute_deviation, sigma_clipped_stats
from astropy.table import Table
from hypothesis import given, settings
from hypothesis import strategies as st
from test_table_scope_group import input_state, table_state

from rastropy import _native, capture_dispatch, use_backend
from rastropy.table.lightcurve import LightCurves, read_lightcurves

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
PINNED = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and _native.short_stack_fp_supported()
)


def build(path, *, issue=None, renamed=False, **options):
    sizes = [3, 1, 5, 8, 17, 19, 46, 202, 2]
    if issue == "empty":
        sizes[1] = 0
    n = sum(sizes)
    names = (
        ["source", "size", "lc", "epoch", "flux", "err", "mask"]
        if renamed
        else ["objectid", "nepochs", "lightcurve", "hmjd", "mag", "magerr", "catflags"]
    )
    ids = np.array([50, 1, 10, 2, 88, 53, 2, -15, 0], dtype="i8")
    t = np.linspace(0, 1000, n)
    v = np.arange(n, dtype="f4")
    e = np.ones(n, dtype="f4")
    f = np.zeros(n, dtype="i4")
    f[2::9] = -1
    e[[0, 10, 12, 22, 34, 41, 52]] = [
        -1,
        0,
        -0.0,
        np.nan,
        np.inf,
        -np.inf,
        np.nextafter(np.float32(0), np.float32(1)),
    ]
    t[20:23] = [-np.inf, np.inf, np.nan]
    v[24:28] = [-np.inf, np.nan, np.inf, -0.0]
    columns = {}
    for j, (name, data) in enumerate(zip(names[3:], (t, v, e, f), strict=True)):
        lengths = sizes.copy()
        if issue == "offset" and j == 2:
            lengths[5] -= 1
            lengths[4] += 1
        values = pa.array(data, mask=(np.arange(n) == 7) if issue == "null" and j == 3 else None)
        offsets = pa.array(np.r_[0, np.cumsum(lengths)].astype("i4"))
        columns[name] = pa.ListArray.from_arrays(offsets, values)
    lc = pa.StructArray.from_arrays(list(columns.values()), names=names[3:])
    if issue == "parent":
        lc = pa.StructArray.from_arrays(
            list(columns.values()), names=names[3:], mask=pa.array([True] + [False] * 8)
        )
    if issue == "ids":
        ids = ids.astype("i4")
    pq.write_table(
        pa.table({names[0]: ids, names[1]: np.array(sizes, dtype="i8"), names[2]: lc}),
        path,
        row_group_size=4,
        data_page_size=64,
        write_batch_size=2,
        **options,
    )
    return ids, sizes, t, v, e, f


@pytest.mark.parametrize("limit", [None, 0, 1, 3, 4, 5, 8, 9, 101])
@pytest.mark.parametrize("minimum", [1, 2, 13, 100, 211])
@pytest.mark.parametrize("encoding", ["dictionary", "plain", "gzip", "v2"])
def test_good_visit_positions_and_limits(tmp_path, limit, minimum, encoding):
    p = tmp_path / "x.parquet"
    ids, sizes, t, v, e, f = build(
        p,
        use_dictionary=encoding != "plain",
        compression="gzip" if encoding == "gzip" else "snappy",
        data_page_version="2.0" if encoding == "v2" else "1.0",
    )
    # Scalar oracle, independently of NumPy reduceat or Arrow offsets.
    keys = []
    counts = []
    kept = []
    pos = good = 0
    for key, n in zip(ids[:limit], sizes[:limit], strict=True):
        accepted = [
            v[j]
            for j in range(pos, pos + n)
            if f[j] == 0 and all(np.isfinite(x[j]) for x in (t, v, e)) and e[j] > 0
        ]
        good += len(accepted)
        if len(accepted) >= minimum:
            keys.append(key)
            counts.append(len(accepted))
            kept.extend(accepted)
        pos += n
    for backend in ("auto", "astropy"):
        with use_backend(backend), capture_dispatch() as hits:
            out = read_lightcurves(p, limit=limit, minimum=minimum)
        for a, b, dt in zip(out[:3], (keys, counts, kept), ("i8", "i8", "f4"), strict=True):
            assert a.flags.writeable and a.dtype == dt and a.ndim == 1
            assert a.tobytes() == np.array(b, dtype=dt).tobytes()
        assert out[3:] == (pos, good)
        if PINNED and pa.__version__ == "23.0.0" and limit != 0:
            route = (
                "rust" if backend == "auto" and encoding in ("dictionary", "plain") else "pyarrow"
            )
            assert {k[1] for k in hits} == {route}


@pytest.mark.parametrize("issue", ["offset", "null", "parent", "ids", "empty"])
def test_nulls_boundaries_and_empty_lists(tmp_path, issue):
    p = tmp_path / "x.parquet"
    build(p, issue=issue)
    observed = []
    for backend in ("auto", "astropy"):
        with use_backend(backend):
            if issue == "empty":
                out = read_lightcurves(p)
                observed.append(tuple(a.tobytes() for a in out[:3]))
            else:
                with pytest.raises(ValueError) as exc:
                    read_lightcurves(p)
                observed.append((type(exc.value), str(exc.value)))
    assert observed[0] == observed[1]


def test_other_names_and_independent_arrays(tmp_path):
    p = tmp_path / "x.parquet"
    build(p, renamed=True)
    kw = dict(
        identifier="source",
        count="size",
        group="lc",
        time="epoch",
        value="flux",
        error="err",
        flags="mask",
    )
    result = read_lightcurves(p, **kw)
    assert len(result.ids) > 1
    result.values[0] = 974
    assert read_lightcurves(p, **kw).values[0] != 974


@pytest.mark.parametrize(
    "bad",
    [
        dict(minimum=0),
        dict(minimum=-1),
        dict(minimum=True),
        dict(minimum=2**31),
        dict(limit=False),
        dict(limit=-1),
        dict(identifier="nepochs"),
        dict(value="hmjd"),
        dict(group="a.b"),
    ],
)
def test_invalid_options_before_io(bad, tmp_path):
    with pytest.raises(ValueError):
        read_lightcurves(tmp_path / "missing", **bad)


def generate(n, duplicate=False):
    rng = np.random.default_rng(248)
    ids = rng.permutation(np.arange(n, dtype=np.int64) - 70)
    if n > 2:
        ids[:2] = [np.iinfo(np.int64).min, np.iinfo(np.int64).max]
    if duplicate:
        ids[-1] = ids[1]
    sizes = rng.integers(1, 80, n, dtype=np.int64)
    values = rng.normal(20, 1, int(sizes.sum())).astype("f4")
    values[::53] = 100
    return LightCurves(ids, sizes, values, len(values), len(values))


def reference(curves, func, kwargs):
    t = Table(
        {"star": np.repeat(curves.ids, curves.counts), "flux": curves.values}, meta=kwargs["meta"]
    )
    t["flux"].unit = kwargs["unit"]
    t["flux"].description = kwargs["description"]
    t["flux"].format = kwargs["format"]
    return t.group_by("star").groups.aggregate(func)


def probe(fn):
    with warnings.catch_warnings(record=True) as events:
        warnings.simplefilter("always")
        out = fn()
        before = input_state(out)
        n = len(out)
        after = input_state(out)
        payload = pickle.dumps(out, protocol=5)
        snapshot = table_state(out)
        if n:
            out["flux"][0] = 0
        out.meta["origin"]["list"].append(3)
        return (
            before,
            after,
            payload,
            snapshot,
            table_state(out),
            [(w.category, str(w.message)) for w in events],
        )


@pytest.mark.parametrize("n", [127, 128, 211])
@pytest.mark.parametrize("dup", [False, True])
@pytest.mark.parametrize(
    "fn",
    [
        np.min,
        np.max,
        np.median,
        np.std,
        np.var,
        mad_std,
        median_absolute_deviation,
        sigma_clipped_stats,
        np.sum,
    ],
)
def test_reduce_then_sort_equal_to_sort_then_reduce(n, dup, fn):
    curves = generate(n, dup)
    before = [v.tobytes() for v in curves[:3]]
    kw = dict(
        identifier="star",
        value="flux",
        description="calibrated flux",
        unit="Jy",
        format=".5f",
        meta={"origin": {"list": [1, 2]}},
    )
    expected = probe(lambda: reference(curves, fn, kw))
    with capture_dispatch() as hits:
        actual = probe(lambda: curves.aggregate(fn, **kw))
    assert actual == expected
    assert kw["meta"]["origin"]["list"] == [1, 2]
    assert [v.tobytes() for v in curves[:3]] == before
    if PINNED:
        fast = not dup and n >= 128 and fn is not np.sum
        assert any(k[1] == "rust" for k in hits) == fast


def test_disabled_and_unknown_callback_use_sorted_groups():
    curves = generate(140)

    def run(backend):
        visited = []

        def custom(x):
            visited.append(x.tobytes())
            return len(x)

        with use_backend(backend), capture_dispatch() as hits:
            out = curves.aggregate(custom)
        assert all(k[1] == "astropy" for k in hits)
        return visited, out.as_array().tobytes()

    assert run("auto") == run("astropy")
    with use_backend("astropy"), capture_dispatch() as hits:
        curves.aggregate(np.std)
    assert all(k[1] == "astropy" for k in hits)


@pytest.mark.parametrize(
    "kind", ["shape", "sum", "negative", "name", "dtype", "short", "long", "missing", "large"]
)
def test_malformed_packed_and_native_buffers(kind):
    c = generate(131)
    if kind in ("short", "long", "missing", "large"):
        n = 4
        ls = [2, 2]
        if kind == "short":
            ls = [2, 1]
        if kind == "long":
            ls = [2, 3]
        if kind == "large":
            ls = [2, np.iinfo(np.int64).max]
        with pytest.raises(ValueError, match="inconsistent"):
            _native.select_visits(
                np.array(ls, dtype="i8"),
                np.ones(n),
                np.ones(n, dtype="f4"),
                np.ones(n, dtype="f4"),
                np.zeros(n - int(kind == "missing"), dtype="i4"),
                1,
            )
        return
    if kind == "sum":
        c.counts[0] += 1
    if kind == "negative":
        c.counts[1] = -1
    if kind == "dtype":
        c = c._replace(values=c.values.astype("f8"))
    if kind == "shape":
        c = c._replace(ids=c.ids[None, :])
    with pytest.raises(ValueError):
        c.aggregate(np.median, value="objectid" if kind == "name" else "mag")


@given(st.lists(st.integers(1, 18), min_size=1, max_size=50), st.integers(1, 20))
@settings(deadline=None, max_examples=60)
def test_generated_nonfinite_and_signed_zero_inputs(lengths, minimum):
    rng = np.random.default_rng(sum(lengths))
    total = sum(lengths)
    times = rng.choice([-np.inf, -1.0, 0.0, 1.0, np.inf, np.nan], total)
    errors = rng.choice([0.0, -0.0, -1.0, 1.0, 2.0, np.nan, np.inf], total).astype("f4")
    data = rng.choice([-np.inf, -0.0, 0.0, np.nan, 12.0, -8.0], total).astype("f4")
    flags = rng.integers(-1, 2, total, dtype="i4")
    selected, sizes, mag, n = _native.select_visits(
        np.array(lengths, dtype="i8"), times, data, errors, flags, minimum
    )
    mask = (
        np.isfinite(times) & np.isfinite(data) & np.isfinite(errors) & (errors > 0) & (flags == 0)
    )
    valid = np.add.reduceat(mask, np.r_[0, np.cumsum(lengths)[:-1]])
    keep = valid >= minimum
    assert (
        n == mask.sum()
        and np.array_equal(sizes, valid[keep])
        and np.array_equal(selected, np.flatnonzero(keep))
    )
    assert mag.tobytes() == data[mask & np.repeat(keep, lengths)].tobytes()
