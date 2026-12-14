"""Public differential tests against the pinned, unmodified Astropy readers."""

import gzip
import io
import random
import warnings
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from astropy import table as ref
from astropy.io import ascii
from astropy.io.ascii import core

from rastropy import _native, capture_dispatch, use_backend
from rastropy import table as lib

FIXED = "ascii.fixed_width_no_header"
DATA = Path(ascii.__file__).parent / "tests/data"
PAIRS = [(ref.Table, lib.Table), (ref.QTable, lib.QTable)]


def observe(cls, data, kw):
    with warnings.catch_warnings(record=True) as messages, capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        try:
            out = cls.read(data, **kw)
        except Exception as exc:
            out = (type(exc), str(exc))
    trace = [{k: v for k, v in row.items() if k != "dt"} for row in ascii.get_read_trace()]
    return out, [(m.category, str(m.message)) for m in messages], trace, dispatch


def compare_tables(actual, expected):
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta
    assert actual.masked == expected.masked and len(actual) == len(expected)
    for name in actual.colnames:
        x, y = actual[name], expected[name]
        assert type(x) is type(y)
        assert x.dtype == y.dtype and x.shape == y.shape and x.strides == y.strides
        assert x.flags.writeable == y.flags.writeable
        assert x.info.unit == y.info.unit
        assert x.info.description == y.info.description
        assert x.info.format == y.info.format
        assert x.info.meta == y.info.meta
        assert np.asarray(x).tobytes() == np.asarray(y).tobytes()
        np.testing.assert_array_equal(np.ma.getmaskarray(x), np.ma.getmaskarray(y))
        for a, b in (
            (np.asarray(x), np.asarray(y)),
            (np.ma.getmaskarray(x), np.ma.getmaskarray(y)),
        ):
            assert a.strides == b.strides
            for flag in ("OWNDATA", "WRITEABLE", "ALIGNED", "C_CONTIGUOUS", "F_CONTIGUOUS"):
                assert a.flags[flag] == b.flags[flag]
        if hasattr(x, "fill_value"):
            np.testing.assert_equal(x.fill_value, y.fill_value)


def check(data, opts, *, pair=PAIRS[0], route="rust", failure=False):
    ref_cls, cls = pair
    initial = deepcopy(opts)
    expected, messages, trace, _ = observe(ref_cls, data, opts)
    assert opts == initial
    actual, seen, history, routes = observe(cls, data, opts)
    assert opts == initial
    assert messages == seen and trace == history
    if route is not None:
        assert [(op, mode, count) for (op, mode, _), count in routes.items()] == [
            ("table.read", route, 1)
        ]
    else:
        assert not routes
    if failure:
        assert type(expected) is tuple
        assert actual == expected
    else:
        assert type(actual) is cls and type(expected) is ref_cls, (actual, expected)
        compare_tables(actual, expected)
    return actual, routes


def matrix(columns, width=36):
    sizes = [len(c) for c in columns]
    data = "".join(
        "".join(f"{c[row % n]:>{width}}" for c, n in zip(columns, sizes, strict=True)) + "\n"
        for row in range(max(40, max(sizes)))
    )
    return data, dict(
        format=FIXED,
        col_starts=[i * width for i in range(len(columns))],
        col_ends=[(i + 1) * width - 1 for i in range(len(columns))],
    )


@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize(
    "select",
    [
        {},
        {"include_names": ["w", "id", "dec"]},
        {"exclude_names": ["dec"]},
        {"include_names": ["id", "dec"], "exclude_names": ["id"]},
    ],
)
@pytest.mark.parametrize("guess", [False, True])
def test_selected_columns_and_mutation(pair, select, guess):
    data, opts = matrix([["0", "+42", "-17"], ["-0", "1.7"], [".1", "", "3"], ["abc", ""]])
    opts.update(names=["id", "dec", "z", "w"], guess=guess, **select)
    actual, _ = check(data, opts, pair=pair)
    key = actual.colnames[0]
    actual[key][0] = 5
    fresh, _ = check(data, opts, pair=pair)
    assert fresh[key][0] != 5
    assert not np.shares_memory(fresh[key], actual[key])


@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize(
    "styles",
    [
        dict(format="ascii.fixed_width"),
        dict(format="ascii.fixed_width_two_line"),
        dict(format=FIXED),
        dict(format=FIXED, names=["id", "z"]),
    ],
)
def test_headers_units_descriptions_and_comments(pair, styles):
    fmt = styles["format"]
    if "two_line" in fmt:
        header, row = "id  z    \n--- -----\n", "  2  3.14\n"
    else:
        header = "" if fmt == FIXED else "|id |z    |\n"
        row = "|  2| 3.14|\n"
    data = "# run 2\n" + header + row * 47 + "# end\n"
    options = dict(styles, data_end=-1, units=["", "deg"], descriptions=["obj", "angle"])
    check(data, options, pair=pair)


@pytest.mark.parametrize("fmt", ["ascii.cds", "ascii.mrt"])
@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize("include", [None, ["Index", "RAh"], ["Index", "Match", "AK", "Fit"]])
def test_machine_readable_tables(fmt, pair, include):
    text = (DATA / "cds.dat").read_text().rstrip("\n")
    text += ("\n" + text.splitlines()[-1]) * 39 + "\n"
    opts = dict(format=fmt)
    if include is not None:
        opts["include_names"] = include
    # With this projection, 7.2.4 attempts to convert a blank AK to float.
    _, routes = check(text, opts, pair=pair, failure=include is not None and "AK" in include)
    assert next(iter(routes))[2].endswith(", 0 numeric")


@pytest.mark.parametrize(
    "tokens, direct",
    [
        (["-9223372036854775808", "9223372036854775807", "+0004"], True),
        (["-0", "1.00", "2.", ".5", "-.0"], True),
        (["-0", "0.", "9223372036854775808"], True),
        (["1.000000000000000111022302462515", "-.000000001"], True),
        (["9223372036854775808", "0.5"], False),
        (["-9223372036854775809"], False),
        ([".2", "+", ".", "--3"], False),
        (["1", "", "-4"], False),
        (["1", "-Infinity", "NaN"], False),
        (["1E+10", "2e-15"], False),
        (["a", "BC", "NULL", ""], False),
        (["0" * 33], False),
        (["1_234", "2"], False),
    ],
)
def test_conversion_boundaries(tokens, direct):
    text, options = matrix([tokens, ["2"]])
    _, dispatch = check(text, options)
    assert next(iter(dispatch))[2].endswith(f", {1 + int(direct)} numeric")


def test_random_decimal_and_integer_columns():
    rng = random.Random(20261206)
    vals = [f"{rng.randrange(10**20)}.{rng.randrange(10**9):09d}" for _ in range(12000)]
    ints = [str(rng.randrange(-(1 << 63), 1 << 63)) for _ in vals]
    _, routes = check(*matrix([vals, ints]))
    assert next(iter(routes))[2].endswith(", 2 numeric")


@pytest.mark.parametrize("count", [1, 31, 32, 33])
def test_row_limits(count):
    check("| 1 | 2 |\n" * count, dict(format=FIXED), route="rust" if count >= 32 else "astropy")


@pytest.mark.parametrize(
    "text, opts, route",
    [
        ("| 1 | 2 |\n" * 40 + "|   | é |\n", dict(format=FIXED), "astropy"),
        ("| 1 | 2 |\n" * 40, dict(format=FIXED, converters={"col1": str}), None),
        ("| 1 | 2 |\n" * 40, dict(format=FIXED, fill_values=[("2", "99")]), None),
        ("| 1 | 2 |\n" * 40, dict(format=FIXED, include_names=[]), "astropy"),
        ("| 1 | 2 |\n" * 40, dict(format=FIXED, col_starts=[0, 4], col_ends=[3, -1]), None),
        ("|a  |a  |\n" + "| 1 | 2 |\n" * 40, dict(format="ascii.fixed_width"), "rust"),
        (
            "012345678\n012\n1\n" * 14,
            dict(format=FIXED, col_starts=[0, 3, 6], col_ends=[2, 5, 8]),
            "rust",
        ),
    ],
)
def test_unusual_inputs(text, opts, route):
    check(text, opts, route=route)


@pytest.mark.parametrize(
    "text, options",
    [
        ("a b\n=== ==-\n2 3\n", dict(format="ascii.fixed_width_two_line")),
        ("| 2 | 3 |\n" * 44, dict(format=FIXED, names=["a"])),
        ("| 2 | 3 |\n" * 44, dict(format=FIXED, names=["a", "a"])),
        ("| 2 | 3 |\n" * 44, dict(format=FIXED, col_starts=[1, 4], col_ends=[2])),
        ("broken header\n" * 40, dict(format="ascii.cds")),
    ],
)
def test_specified_failures(text, options):
    check(text, options, route=None, failure=True)


def test_registry_and_custom_reader():
    fmt = FIXED
    seen = []
    registry = lib.Table.read.registry

    def custom(source, **options):
        seen.append((source, options))
        return lib.Table({"ok": [1]})

    registry.register_reader(fmt, lib.Table, custom)
    try:
        out = lib.Table.read("whatever", format=fmt)
        assert seen == [("whatever", {})]
        assert out.colnames == ["ok"]
    finally:
        registry.unregister_reader(fmt, lib.Table)
    assert ref.Table.read.registry is registry
    check("| 1 | 2 |\n" * 32, dict(format=fmt))


def test_disable_file_like_custom_splitter_and_subclass(monkeypatch):
    data, options = matrix([["1"], ["2"]])
    with use_backend("astropy"):
        check(data, options, route=None)
    with capture_dispatch() as seen:

        class Derived(lib.Table):
            pass

        assert type(Derived.read(data, **options)) is Derived
        for original, candidate in PAIRS:
            for kind, value in [(io.StringIO, data), (io.BytesIO, data.encode())]:
                streams = [kind(value), kind(value)]
                first, *info = observe(original, streams[0], options)
                second, *other = observe(candidate, streams[1], options)
                assert info == other
                if kind is io.StringIO:
                    assert first[0] is TypeError and second == first
                else:
                    compare_tables(second, first)
                assert not any(s.closed for s in streams)
                assert streams[0].tell() == streams[1].tell()
        assert (
            len(
                lib.Table.read(
                    data, data_splitter_cls=ascii.fixedwidth.FixedWidthSplitter, **options
                )
            )
            == 40
        )
    assert not seen
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    check(data, options, route=None)


def test_compressed_file_and_unusual_columns(tmp_path):
    text, opts = matrix([["00"], [".125"], ["x", "???"]])
    path = tmp_path / "catalog.dat.gz"
    path.write_bytes(gzip.compress(text.encode("ascii")))
    before = path.read_bytes()
    check(path, opts)
    check(str(path), opts)
    assert path.read_bytes() == before


def test_native_declines_and_ascii_slices():
    def split(lines, spans):
        return _native.fixed_width_columns(lines, spans)

    class Subclass(str):
        pass

    for rows in ([], [None], ["1", "π"], [Subclass("1")], ["\ud800"]):
        assert split(rows, [(0, None, True)]) is None
    assert split(["a"], []) is None
    assert split(["a"], [(0, 1, True)] * 513) is None
    assert split(["a"] * 62501, [(0, 1, True)] * 512) is None
    lines = [chr(ch) + " abc " + chr(ch) for ch in range(128)]
    spans = [(a, b, False) for a in range(11) for b in [*range(11), None]]
    assert split(lines, spans) == [[line[a:b].strip() for line in lines] for a, b, _ in spans]


def test_converter_replacement(monkeypatch):
    monkeypatch.setattr(core.TableOutputter, "default_converters", [core.convert_numpy(str)])
    _, dispatch = check(*matrix([["1", "2"], ["0.5"]]))
    assert next(iter(dispatch))[2].endswith(", 0 numeric")


@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize("mode", ["auto", "astropy"])
def test_mask_storage_and_mutation(pair, mode):
    text = "| 1 |   |\n| 2 | xx|\n" * 21
    with use_backend(mode):
        out, _ = check(
            text, dict(format=FIXED), pair=pair, route="rust" if mode == "auto" else None
        )
    col = out["col2"]
    mask = np.ma.getmaskarray(col)
    assert mask.flags.owndata == (pair[0] is ref.Table)
    assert mask[0] and not mask[1]
    mask[1] = True
    assert col.mask[1] and col[1] is np.ma.masked
    col[0] = "ok"
    assert not mask[0] and col[0] == "ok"


def indexed_catalog(fmt=FIXED, count=503, newline="\n"):
    sep = " " if fmt.endswith("two_line") else "|"

    def row(a, b, c):
        return f"{a:>6}{sep}{b:>10}{sep}{c:>5}"

    lines = [" # title", "", "\t"]
    if fmt != FIXED:
        lines.append(row("id", "flux", "label"))
    if fmt.endswith("two_line"):
        lines.append("------ ---------- -----")
    for i in range(count):
        if i in (0, 4, 200, count - 1):
            lines.extend([f"\t  # note {i}", "  "])
        lines.append(row(str(i), f"{i / 31:.5f}", "" if i % 7 == 0 else "g"))
    return newline.join(lines + [" # after rows"])


@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize("fmt", [FIXED, "ascii.fixed_width", "ascii.fixed_width_two_line"])
@pytest.mark.parametrize("kind", ["str", "file", "gzip"])
@pytest.mark.parametrize("guess", [None, False, True])
def test_indexed_input_and_full_metadata(pair, fmt, kind, guess, tmp_path):
    data = indexed_catalog(fmt, newline="\r\n")
    opts = dict(format=fmt, names=["i", "f", "label"], data_start=6, data_end=417)
    if guess is not None:
        opts["guess"] = guess
    if kind != "str":
        p = tmp_path / "catalog.without_suffix"
        raw = data.encode()
        p.write_bytes(raw if kind == "file" else gzip.compress(raw))
        data = p
    result, counters = check(data, opts, pair=pair)
    assert len(result) == 411
    assert result.meta["comments"] == [
        "title",
        "note 0",
        "note 4",
        "note 200",
        "note 502",
        "after rows",
    ]
    assert next(iter(counters))[2].startswith("gzip, " if kind == "gzip" else "indexed, ")


@pytest.mark.parametrize("start,end", [(0, 32), (1, None), (19, 51), (0, None), (6, 38)])
@pytest.mark.parametrize("newline", ["\r\n", "\n"])
def test_native_materialization_and_prefix(start, end, newline):
    text = indexed_catalog(count=75, newline=newline)
    all_lines = text.splitlines()
    data = [s for s in all_lines if s.strip() and not s.lstrip().startswith("#")]
    comments = [s for s in all_lines if s.lstrip().startswith("#")]
    for payload in [text, text.encode(), gzip.compress(text.encode())]:
        batch = _native.fixed_width_source(payload, start, end)
        assert len(batch) == len(data[start:end])
        assert batch.materialize() == data[start:end]
        head = batch.header()
        assert [s for s in head if s.lstrip().startswith("#")] == comments
        assert [s for s in head if not s.lstrip().startswith("#")] == data[: max(2, start + 1)]
        assert batch.columns([]) is None
        assert batch.columns([(0, None, True)] * 513) is None
        x, y = batch.columns([(0, 6, True), (7, 17, False)])
        assert x.tolist() == list(range(75))[start:end]
        assert y == [line[7:17].strip() for line in data[start:end]]
        x[0] = -999
        assert batch.columns([(0, 6, True)])[0][0] == start


@pytest.mark.parametrize("sep", ["\r", "\v", "\f", "\x1c", "\x1d", "\x1e"])
def test_nonstandard_splitlines_fallback(sep):
    data = indexed_catalog() + "\n" + indexed_catalog(newline=sep)
    assert _native.fixed_width_source(data, 0, None) is None
    _, route = check(data, dict(format=FIXED, guess=False))
    assert next(iter(route))[2].startswith("fixed width:")


@pytest.mark.parametrize("guess", [False, True])
@pytest.mark.parametrize(
    "case",
    ["crc", "length", "cut", "tail", "pad", "members", "empty_member", "header_crc", "encoding"],
)
def test_gzip_declines_preserve_reference_behavior(tmp_path, guess, case):
    raw = indexed_catalog().encode()
    data = gzip.compress(raw)
    if case == "crc":
        data = data[:-8] + bytes([data[-8] ^ 1]) + data[-7:]
    elif case == "length":
        data = data[:-4] + b"\xff" * 4
    elif case == "cut":
        data = data[:-6]
    elif case == "tail":
        data += b"bad tail"
    elif case == "pad":
        data += b"\x00" * 8
    elif case == "members":
        data = gzip.compress(raw[:100]) + gzip.compress(raw[100:])
    elif case == "empty_member":
        data += gzip.compress(b"")
    elif case == "header_crc":
        data = data[:3] + b"\x02" + data[4:10] + b"\x00\x00" + data[10:]
    else:
        data = gzip.compress(raw + b"\n\xff")
    assert len(data) > 512 and _native.fixed_width_source(data, 0, None) is None
    path = tmp_path / "table.gz"
    path.write_bytes(data)
    opts = dict(format=FIXED, guess=guess, encoding="utf-8")
    expected, warnings, trace, _ = observe(ref.Table, path, opts)
    result, seen, history, counts = observe(lib.Table, path, opts)
    assert warnings == seen and trace == history
    assert all(not key[2].startswith("gzip,") for key in counts)
    if type(expected) is tuple:
        assert result == expected
    else:
        compare_tables(result, expected)
    assert path.read_bytes() == data


@pytest.mark.parametrize("size", [4095, 4096, 4097, 20001])
@pytest.mark.parametrize("last", ["-0.0", "100", "9223372036854775808", "n/a", "", "1.2e-4"])
def test_last_token_changes_numeric_inference(size, last):
    values = ["-0"] + ["01"] * (size - 2) + [last]
    data, opts = matrix([values, [".3", "2.", "-0.0"], ["0", "1"]], width=22)
    result, counts = check(data, opts)
    assert len(result) == size
    assert next(iter(counts))[2].startswith("indexed, ")


def test_batch_range_declines_custom_rules_and_replaced_file(tmp_path):
    p = tmp_path / "x.gz"
    p.write_bytes(gzip.compress(indexed_catalog().encode()))
    opts = dict(format=FIXED, guess=False)
    first, _ = check(p, opts)
    for extra in (
        dict(data_end=-3),
        dict(data_start=-45),
        dict(comment=r"\s*#"),
        dict(encoding="latin-1"),
    ):
        _, counts = check(p, dict(opts, **extra))
        assert not next(iter(counts))[2].startswith("gzip, ")
    p.write_bytes(gzip.compress(indexed_catalog(count=710).encode()))
    second, _ = check(p, opts)
    assert len(first) == 503 and len(second) == 710
    with use_backend("astropy"):
        check(p, opts, route=None)
    check(p, dict(opts, include_names=[]), route="astropy")


def test_indexed_gzip_multiple_header_and_converter_options(tmp_path):
    p = tmp_path / "objects.gz"
    p.write_bytes(gzip.compress(indexed_catalog().encode()))
    for extra in [dict(fast_reader=False), dict(fast_reader=True), dict(encoding="ascii")]:
        _, counts = check(str(p), dict(format=FIXED, **extra))
        assert next(iter(counts))[2].startswith("gzip, ")
    for extra in [dict(names=["a", "a", "a"]), dict(col_starts=[1, 4], col_ends=[3])]:
        check(p, dict(format=FIXED, **extra), route=None, failure=True)


def test_batch_keeps_complete_rows_when_projection_is_declined():
    text = indexed_catalog()
    assert _native.fixed_width_source(text, 0, 31) is None
    assert _native.fixed_width_source(text, 4097, None) is None
    assert _native.fixed_width_source(text + "\n\ud800", 0, None) is None
    assert _native.fixed_width_source(text + "\nµ", 0, None) is None
    assert _native.fixed_width_source(bytearray(text.encode()), 0, None) is None
    assert _native.fixed_width_source(("# note\n" * 70000) + text, 0, None) is None
    # Dropping all columns is still an actual reference conversion.
    check(text, dict(format=FIXED, include_names=["absent"]), route="astropy")
