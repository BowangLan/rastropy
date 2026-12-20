"""Full FITS summaries, display streams, malformed layouts and dispatch ownership."""

import contextvars
import inspect
import io
import os
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_info as impl
from rastropy import _native

ORIGINAL = fits.info
SCOPE = rt.accelerate_fits_info
ACTIVE = pytest.mark.skipif(not impl._SUPPORTED, reason="qualified summary reader only")
FAST = ("fits.info", "rust", "HDU summaries")
SLOW = ("fits.info", "astropy", "outside local summary domain")


def typed(result):
    if isinstance(result, (list, tuple)):
        return type(result), tuple(typed(x) for x in result)
    return type(result), result


def observe(fn, source, mode, /, **kw):
    stdout = io.StringIO()
    output = io.StringIO("Initial\ntrailer")
    output.seek(8)
    args = [source]
    if mode == "false":
        args.append(False)
    elif mode == "explicit":
        kw["output"] = output
    elif mode == "stdout":
        kw["output"] = None
    elif mode == "bad":
        args.append(True)
    elif mode == "closed":
        output.close()
        args.append(output)
    elif mode == "duplicate":
        args.append(False)
        kw["output"] = output
    else:
        assert mode == "default"
    with warnings.catch_warnings(record=True) as notes, redirect_stdout(stdout):
        warnings.simplefilter("always")
        try:
            value = ("return", typed(fn(*args, **kw)))
        except Exception as exc:
            value = ("raise", type(exc), exc.args, str(exc))
    stream = (output.getvalue(), output.tell()) if not output.closed else None
    return value, stdout.getvalue(), stream, [(w.category, str(w.message)) for w in notes]


def compare(source, mode="false", /, *, direct=True, **kw):
    ref = observe(ORIGINAL, source, mode, **kw)
    with rt.capture_dispatch() as log, SCOPE():
        assert observe(fits.info, source, mode, **kw) == ref
    assert log == ({FAST if direct else SLOW: 1} if impl._SUPPORTED and mode != "duplicate" else {})
    assert ORIGINAL is convenience.info is fits.info
    return ref


def make_hdus():
    prim = fits.PrimaryHDU()
    prim.header["OBJECT"] = "PDS 456"
    prim.header.add_history("A")
    prim.header.add_history("B")
    prim.header["TIERABSO"] = (None, "absolute time error")
    prim.header["LONGKEY"] = "spectrum " * 19
    events = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="I", format="J", array=np.arange(3, dtype=np.int32)),
            fits.Column(name="P", format="4A", array=["COS", "ACS", "STIS"]),
            fits.Column(name="V", format="3D", array=np.zeros((3, 3))),
        ],
        name="EVENTS",
    )
    events.header["EXTVER"] = 2
    empty = fits.BinTableHDU.from_columns([fits.Column(name="W", format="E")])
    dq = fits.ImageHDU(np.zeros((3, 5), dtype="u4"), name="DQ")
    image = fits.ImageHDU(np.zeros((2, 4, 6), dtype="f4"), name="SCI")
    image.header["EXTNAME"] = "Camera.Ccd mix"
    return fits.HDUList([prim, events, empty, dq, image, fits.ImageHDU()])


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "β galaxy.fits"
    make_hdus().writeto(path)
    return path


@pytest.mark.parametrize(
    "mode", ["default", "false", "explicit", "stdout", "bad", "closed", "duplicate"]
)
@pytest.mark.parametrize("name", ["absolute", "relative", "path"])
def test_streams_results_and_filename(sample, mode, name, monkeypatch):
    data = sample.read_bytes()
    monkeypatch.chdir(sample.parent)
    src = {"absolute": str(sample), "relative": ".//" + sample.name, "path": sample}[name]
    value, stdout, target, notes = compare(src, mode, direct=mode not in ("bad", "duplicate"))
    assert sample.read_bytes() == data
    if mode in ("bad", "closed", "duplicate"):
        assert value[0] == "raise"
    else:
        assert value[0] == "return" and not notes
    if mode in ("default", "stdout"):
        assert stdout.startswith(f"Filename: {src}\n") and stdout.endswith("   \n")
        assert "Camera.Ccd mix" in stdout and "int32 (rescales to uint32)" in stdout
    elif mode == "explicit":
        assert target[0].startswith(f"Initial\nFilename: {src}\n")
        assert stdout == ""


def test_expected_field_order_and_freshness(sample):
    with SCOPE():
        a = fits.info(sample, output=False)
        b = convenience.info(sample, False)
    assert a == b and a is not b and all(type(row) is tuple for row in a)
    assert len(a) == 6
    assert a[1][1:4] == ("EVENTS", 2, "BinTableHDU")
    assert a[1][5:] == ("3R x 3C", "[J, 4A, 3D]", "")
    assert a[2][5:] == ("0R x 1C", "[E]", "")
    assert a[3][5:7] == ((5, 3), "int32 (rescales to uint32)")
    assert a[4][5:7] == ((6, 4, 2), "float32")
    assert a[5][5:7] == ((), "")
    a.clear()
    assert len(b) == 6


@pytest.mark.parametrize("dtype", ["u1", "i2", "i4", "i8", "f4", "f8"])
@pytest.mark.parametrize("shape", [(1,), (7, 16), (2, 3, 4), (1, 3, 5, 7), (2, 1, 1, 1, 1)])
def test_nonempty_primary_and_extension(tmp_path, dtype, shape):
    path = tmp_path / "nonempty.fits"
    data = np.zeros(shape, dtype=dtype)
    fits.HDUList([fits.PrimaryHDU(data), fits.ImageHDU(data)]).writeto(path)
    compare(path, direct=len(shape) <= 4)
    compare(path, "default", direct=len(shape) <= 4)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"memmap": False},
        {"ignore_missing_end": False},
        {"ignore_missing_end": True},
        {"lazy_load_hdus": False},
        {"checksum": True},
        {"uint": False},
        {"do_not_scale_image_data": True},
        {"mode": "readonly"},
        {"ignore_missing_simple": True},
        {"mode": "invalid"},
    ],
)
def test_other_options_pass_through(sample, kwargs):
    compare(sample, direct=False, **kwargs)


@pytest.mark.parametrize(
    "kind",
    [
        "bytes",
        "stream",
        "open",
        "missing",
        "directory",
        "nonfits",
        "empty",
        "invalid",
        "tilde",
        "colon",
    ],
)
def test_other_sources(sample, kind, monkeypatch):
    monkeypatch.chdir(sample.parent)
    if kind in ("stream", "open"):

        def outcome(fn):
            with (
                io.BytesIO(sample.read_bytes()) if kind == "stream" else sample.open("rb")
            ) as stream:
                before = stream.tell()
                result = observe(fn, stream, "false")
                return before, result, stream.closed, None if stream.closed else stream.tell()

        reference = outcome(ORIGINAL)
        with SCOPE(), rt.capture_dispatch() as log:
            assert outcome(fits.info) == reference
        assert log == ({SLOW: 1} if impl._SUPPORTED else {})
        return
    if kind == "bytes":
        result = os.fsencode(sample)
    elif kind == "missing":
        result = "missing.fits"
    elif kind == "directory":
        result = Path("directory.fits")
        result.mkdir()
    else:
        result = dict(
            nonfits="file.fit",
            empty="empty.fits",
            invalid="bad.fits",
            tilde="~x.fits",
            colon="x:ok.fits",
        )[kind]
        Path(result).write_bytes(
            dict(empty=b"", invalid=b"?" * 2880).get(kind, sample.read_bytes())
        )
    compare(result, direct=False)


@ACTIVE
@pytest.mark.parametrize(
    "damage",
    ["missing", "padding", "offset", "flag", "format", "checksum", "extra", "truncated", "later"],
)
def test_never_print_partial_or_duplicate_summaries(sample, damage):
    blob = sample.read_bytes()
    with fits.open(sample) as h:
        event, dq, last = (h[i]._header_offset for i in (1, 3, 5))

    def edit(data, start, key, value):
        i = data.index(key, start)
        return data[:i] + value.ljust(80) + data[i + 80 :]

    variants = {
        "missing": lambda: edit(blob, event, b"TFORM1  ", b"OTHER   = 'K       '"),
        "padding": lambda: blob[:-1] + b"X",
        "offset": lambda: edit(blob, dq, b"BZERO   ", b"BZERO   =                    1"),
        "flag": lambda: edit(blob, last, b"GCOUNT  ", b"GCOUNT  =                    0"),
        "format": lambda: edit(blob, event, b"TFORM2  ", b"TFORM2  = 'PD(1)   '"),
        "checksum": lambda: edit(blob, event, b"EXTNAME ", b"CHECKSUM= 'broken  '"),
        "extra": lambda: blob + b"\0" * 2880,
        "truncated": lambda: blob[: last - 2880],
        "later": lambda: edit(blob, last, b"XTENSION", b"XTENSION= 'OTHER   '"),
    }
    sample.write_bytes(variants[damage]())
    for mode in ("false", "default", "explicit"):
        compare(sample, mode, direct=False)


class Writer:
    def __init__(self, fail_at):
        self.fail_at = fail_at
        self.events = []

    def record(self, key, arg):
        self.events.append((key, arg))
        if len(self.events) == self.fail_at:
            raise OSError("full")

    def write(self, text):
        self.record("write", text)

    def flush(self):
        self.record("flush", None)


@pytest.mark.parametrize("at", [0, 1, 2, 3])
@pytest.mark.parametrize("default", [False, True])
def test_writer_behavior_even_after_exception(sample, at, default):
    def action(fn):
        stream = Writer(at)
        try:
            with redirect_stdout(stream):
                val = fn(sample) if default else fn(sample, stream)
        except OSError as error:
            val = error.args
        return val, stream.events

    expected = action(ORIGINAL)
    with SCOPE(), rt.capture_dispatch() as calls:
        assert action(fits.info) == expected
    assert len(expected[1]) == (at or 3)
    assert calls == ({FAST if default else SLOW: 1} if impl._SUPPORTED else {})


def test_text_output_and_position(sample, tmp_path):
    out = tmp_path / "rows.txt"

    def render(fn):
        with out.open("w+", encoding="utf-8") as stream:
            stream.write("FIRST\n")
            ret = fn(sample, output=stream)
            assert stream.closed is False
            return ret, stream.tell(), out.read_bytes()

    before = render(ORIGINAL)
    with SCOPE(), rt.capture_dispatch() as log:
        assert render(fits.info) == before
    assert log == ({FAST: 1} if impl._SUPPORTED else {})


@ACTIVE
def test_scopes_saved_references_threads_and_errors(sample):
    result = ORIGINAL(sample, False)

    def act():
        with rt.capture_dispatch() as log:
            assert fits.info(sample, False) == result
        return dict(log)

    outside = contextvars.Context()
    with pytest.raises(RuntimeError, match="abort"), SCOPE():
        wrapped = fits.info
        assert wrapped is convenience.info and wrapped is not ORIGINAL
        assert inspect.signature(wrapped) == inspect.signature(ORIGINAL)
        with SCOPE():
            assert fits.info is wrapped and act() == {FAST: 1}
        with rt.use_backend("astropy"):
            assert act() == {SLOW: 1}
        assert outside.run(act) == {SLOW: 1}
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(act).result() == {SLOW: 1}
            assert pool.submit(contextvars.copy_context().run, act).result() == {SLOW: 1}
        with rt.capture_dispatch() as log:
            assert ORIGINAL(sample, False) == result
        assert not log
        raise RuntimeError("abort")
    assert fits.info is convenience.info is ORIGINAL
    with rt.capture_dispatch() as log:
        assert wrapped(sample, False) == result
    assert log == {SLOW: 1}
    with rt.use_backend("astropy"), SCOPE():
        assert fits.info is ORIGINAL


@ACTIVE
def test_reread_and_no_retained_source(sample):
    with SCOPE(), rt.capture_dispatch() as log:
        before = fits.info(sample, False)
        with fits.open(sample, mode="update") as f:
            f[1].header["EXTNAME"] = "ANOTHER"
        assert fits.info(sample, False)[1][1] == "ANOTHER"
        alt = sample.with_name("replace.fits")
        make_hdus().writeto(alt)
        alt.replace(sample)
        assert fits.info(sample, False) == before
        sample.unlink()
        with pytest.raises(FileNotFoundError):
            fits.info(sample)
    assert before[1][1] == "EVENTS"
    assert log == {FAST: 3, SLOW: 1}


@ACTIVE
def test_replaced_binding(sample, monkeypatch):
    sentinel = object()

    def substitute(*args, **kw):
        return sentinel

    with monkeypatch.context() as patch:
        patch.setattr(fits, "info", substitute)
        with SCOPE():
            assert fits.info(sample) is sentinel
            assert convenience.info is ORIGINAL
    try:
        with SCOPE():
            convenience.info = substitute
            assert fits.info(sample, False) == ORIGINAL(sample, False)
        assert fits.info is ORIGINAL and convenience.info is substitute
    finally:
        convenience.info = ORIGINAL


@ACTIVE
def test_live_implementation_and_defaults(sample, monkeypatch):
    original = fits.PrimaryHDU._summary

    def alternative(h):
        row = original(h)
        return ("ALTERNATE",) + row[1:]

    with SCOPE(), rt.capture_dispatch() as log:
        with monkeypatch.context() as patch:
            patch.setattr(fits.PrimaryHDU, "_summary", alternative)
            assert fits.info(sample, False)[0][1] == "ALTERNATE"
        with monkeypatch.context() as patch:
            patch.setitem(impl.image.BITPIX2DTYPE, -32, "float_alt")
            assert fits.info(sample, False)[4][6] == "float_alt"
        with monkeypatch.context() as patch:
            patch.setattr(fits.BinTableHDU, "_default_name", "TABLE")
            assert fits.info(sample, False)[2][1] == "TABLE"
        with monkeypatch.context() as patch:
            patch.setattr(_native, "fits_info_hdu", None)
            assert fits.info(sample, False) == ORIGINAL(sample, False)
        with fits.conf.set_temp("enable_uint", False):
            assert fits.info(sample, False) == ORIGINAL(sample, False)
        assert fits.info(sample, False) == ORIGINAL(sample, False)
    assert log == {SLOW: 5, FAST: 1}


def header_bytes(keys, blocks):
    assert 0 < len(keys) < blocks * 36
    body = keys + ["HISTORY unchanged"] * (blocks * 36 - 1 - len(keys)) + ["END"]
    return "".join(line.ljust(80) for line in body).encode("ascii")


def minimal(blocks, primary=False, payload=0):
    keys = [
        "SIMPLE  =                    T" if primary else "XTENSION= 'IMAGE   '",
        "BITPIX  =                    8",
        f"NAXIS   = {int(payload > 0):20}",
    ]
    if payload:
        keys.append(f"NAXIS1  = {payload:20}")
    if primary:
        keys.append("EXTEND  =                    T")
    else:
        keys.extend(["PCOUNT  =                    0", "GCOUNT  =                    1"])
    return header_bytes(keys, blocks) + bytes(2880 * ((payload + 2879) // 2880))


class Track(io.BytesIO):
    def __init__(self, binary, short=0):
        super().__init__(binary)
        self.short = short
        self.reads = []

    def read(self, n):
        self.reads.append((self.tell(), n))
        return super().read(n - int(self.short == len(self.reads)))


@pytest.mark.parametrize(
    "first,second,third",
    [
        (1, 1, 1),
        (15, 2, 2),
        (7, 9, 9),
        (3, 13, 16),
        (16, 16, 16),
        (16, 1, 9),
        (16, 8, 8),
        (1, 17, 1),
    ],
)
def test_window_edges(first, second, third, tmp_path):
    data = minimal(first, True) + minimal(second) + minimal(third, payload=1)
    f = tmp_path / "window.fits"
    f.write_bytes(data)
    compare(f, direct=second <= 16)
    source = Track(data)
    rows = impl._scan(source, len(data))
    assert (rows is None) == (second > 16)
    if rows:
        assert [r[3] for r in rows] == [n * 36 - 1 for n in (first, second, third)]
        assert [r[4] for r in rows] == [(), (), (1,)]
    end = 0
    for i, (start, n) in enumerate(source.reads, 1):
        assert end <= start and 2880 <= n <= 16 * 2880 and n % 2880 == 0
        end = start + n
        assert end <= len(data)
        short = Track(data, i)
        assert impl._scan(short, len(data)) is None


def test_crosses_large_body_with_a_single_seek(tmp_path):
    head = minimal(1, True, 2**20 + 1)
    blob = head + minimal(10, payload=17)
    path = tmp_path / "long.fits"
    path.write_bytes(blob)
    compare(path)
    stream = Track(blob)
    assert len(impl._scan(stream, len(blob))) == 2
    assert stream.reads == [(0, 16 * 2880), (len(head), 8 * 2880), (len(head) + 8 * 2880, 3 * 2880)]


@pytest.mark.parametrize("n", [127, 128, 129])
def test_hdu_limit(tmp_path, n):
    path = tmp_path / "many.fits"
    path.write_bytes(minimal(1, True) + minimal(1) * (n - 1))
    compare(path, direct=n <= impl._LIMIT)


@given(
    sizes=st.lists(st.integers(1, 16), min_size=1, max_size=6),
    lengths=st.lists(
        st.sampled_from([0, 1, 2879, 2880, 2881, 40961, 46081]), min_size=6, max_size=6
    ),
)
@settings(max_examples=60, deadline=None)
def test_mixed_header_and_payload_sizes(sizes, lengths):
    body = b"".join(minimal(n, i == 0, lengths[i]) for i, n in enumerate(sizes))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "many.fits"
        path.write_bytes(body)
        compare(path)
        compare(path, "default")
        file = Track(body)
        rows = impl._scan(file, len(body))
        assert rows is not None and len(rows) == len(sizes)
        assert sum(n for _, n in file.reads) <= min(len(body), len(rows) * 16 * 2880)
        assert all(a + n <= b for (a, n), (b, _) in zip(file.reads, file.reads[1:]))


def test_qualified_summary_scope():
    if impl.headers._SUPPORTED:
        assert impl._SUPPORTED
    assert sys.modules["astropy.io.fits"].info is ORIGINAL


@pytest.mark.parametrize("scoped", [False, True])
def test_report_bytes_and_failure_side_effects(sample, tmp_path, scoped):
    from contextlib import nullcontext

    from examples.fits_file_inventory import display, save_report, summaries

    paths = [str(sample), str(sample)]
    baseline = io.StringIO()
    with redirect_stdout(baseline):
        for path in paths:
            ORIGINAL(path)
    rows = [ORIGINAL(path, False) for path in paths]
    out = tmp_path / "inventory.txt"
    with SCOPE() if scoped else nullcontext():
        typed_rows = summaries(iter(paths))
        assert typed(typed_rows) == typed(rows)
        stream = io.StringIO()
        with redirect_stdout(stream):
            assert display(paths) is None
        assert stream.getvalue() == baseline.getvalue()
        assert save_report(iter(paths), out) is None
        with pytest.raises(FileExistsError):
            save_report(paths, out)
        assert out.read_bytes() == baseline.getvalue().encode("utf-8")
        bad = tmp_path / "partial.txt"
        with pytest.raises(FileNotFoundError):
            save_report([*paths, tmp_path / "lost.fits"], bad)
        assert bad.read_bytes() == out.read_bytes()
        assert summaries([]) == []
        empty = tmp_path / "empty.txt"
        save_report([], empty)
        assert empty.read_bytes() == b""
