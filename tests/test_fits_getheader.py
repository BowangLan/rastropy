"""Differential checks for editable Header objects returned from local FITS files."""

import contextvars
import inspect
import io
import os
import sys
import sysconfig
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_getheader as impl
from rastropy import _native

ORIGINAL = fits.getheader
SCOPE = rt.accelerate_fits_getheader
ACTIVE = pytest.mark.skipif(not impl._SUPPORTED, reason="qualified FITS reader only")
SLOW = ("fits.getheader", "astropy", "outside local header domain")


def route(name):
    return ("fits.getheader", "rust", name)


def data(kind="primary", *, value="COS", extra=0):
    primary = fits.PrimaryHDU(
        np.arange(24, dtype=">i2").reshape((2, 3, 4)) if kind == "cube" else None
    )
    hdus = [primary]
    if kind in ("image", "unsigned"):
        ds = np.arange(42, dtype="u2" if kind == "unsigned" else ">f4")
        hdus.append(fits.ImageHDU(ds.reshape(6, 7), name="SCI"))
    if kind in ("table", "empty"):
        n = 3 if kind == "table" else 0
        hdus.append(
            fits.BinTableHDU.from_columns(
                [
                    fits.Column(name="TIME", format="D", array=np.arange(n, dtype=">f8")),
                    fits.Column(name="X", format="I", array=np.arange(n, dtype=">i2")),
                ],
                name="EVENTS",
            )
        )
    header = hdus[-1].header
    header["TELESCOP"] = (value, "telescope")
    header["EXP_ID"] = "A01"
    header["COUNT"] = -4
    header["WEIGHT"] = -0.0
    header["KEEP"] = True
    header.append(("EXP_ID", "A02", "second occurrence"), end=True)
    header.add_blank("detector")
    header.add_comment("Read TELESCOPE")
    header.add_history("Expose")
    header.add_history("Measure")
    for i in range(extra):
        header[f"X{i}"] = i
    out = io.BytesIO()
    fits.HDUList(hdus).writeto(out)
    return out.getvalue()


def freeze(value):
    if type(value) is float:
        return float, value.hex()
    return type(value), value


def state(h):
    fields = []
    for c in h._cards:
        fields.append((type(c), [(k, freeze(v)) for k, v in vars(c).items()]))
    indexes = [
        (type(index), index.default_factory, [(k, tuple(v)) for k, v in index.items()])
        for index in (h._keyword_indices, h._rvkc_indices)
    ]
    return type(h), tuple(vars(h)), type(h._cards), fields, indexes, h._modified


def change(h):
    start = state(h)
    fields = list(h.keys()), list(h["HISTORY"]), list(h["COMMENT"])
    selected = [
        freeze(h[x]) for x in ("telescop", "EXP_ID", ("EXP_ID", 1), "WEIGHT", "COUNT", "KEEP")
    ]
    positions = h.index("EXP_ID"), h.count("EXP_ID"), h.comments["TELESCOP"]
    after_access = state(h)
    saved = h.copy()
    h["TELESCOP"] = ("NEW", "changed")
    h["EXP_ID", 1] = "NEXT"
    h.comments["COUNT"] = "updated"
    h.insert("KEEP", ("LOCAL", 42))
    del h["WEIGHT"]
    h.add_history("Reduced")
    h.append(("LAST", 1.25))
    after_edits = state(h)
    payload = io.BytesIO()
    h.tofile(payload)
    text = saved.tostring()
    reparsed = fits.Header.fromstring(payload.getvalue())
    return (
        start,
        fields,
        selected,
        positions,
        after_access,
        after_edits,
        payload.getvalue(),
        text,
        reparsed.tostring(),
        state(h),
        state(saved),
    )


def observe(fn, *args, inspect_result=False, **kwargs):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            h = fn(*args, **kwargs)
        except Exception as e:
            result = "error", type(e), e.args, str(e)
        else:
            result = "ok", change(h) if inspect_result else (state(h), h.tostring())
    return result, [(w.category, str(w.message)) for w in notes]


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("primary", "primary"),
        ("cube", "primary"),
        ("empty", "binary table"),
        ("table", "binary table"),
        ("image", "image"),
    ],
)
@pytest.mark.parametrize("forms", ["positional", "keyword", "scale", "named-argument"])
@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("value", ["COS", "X" * 173])
def test_lazy_state_and_later_edits(tmp_path, kind, expected, forms, as_path, value):
    file = tmp_path / "clean.fits"
    original = data(kind, value=value)
    file.write_bytes(original)
    path = file if as_path else str(file)
    i = int(expected != "primary")
    args, kw = {
        "positional": ((path, i), {}),
        "keyword": ((path,), dict(ext=i)),
        "scale": ((path, i), dict(do_not_scale_image_data=True)),
        "named-argument": ((), dict(filename=path, **({"ext": 1} if i else {}))),
    }[forms]
    before = observe(ORIGINAL, *args, inspect_result=True, **kw)
    assert before[0][0] == "ok"
    with SCOPE(), rt.capture_dispatch() as log:
        assert observe(fits.getheader, *args, inspect_result=True, **kw) == before
    assert log == ({route(expected): 1} if impl._SUPPORTED else {})
    assert file.read_bytes() == original
    assert fits.getheader is convenience.getheader is ORIGINAL


@pytest.mark.parametrize("kind", ["primary", "cube", "image", "table"])
def test_mutable_cards_and_indexes_are_unique(tmp_path, kind):
    file = tmp_path / "owners.fits"
    file.write_bytes(data(kind))
    ext = int(kind in ("image", "table"))
    with SCOPE():
        first = fits.getheader(file, ext)
        expected = state(first)
        other = fits.getheader(file, ext)
        assert type(first) is type(other) is fits.Header and first is not other
        assert first._cards is not other._cards
        for left, right in zip(first._cards, other._cards, strict=True):
            assert left is not right and type(left) is type(right) is fits.Card
            assert vars(left) is not vars(right)
        assert first._keyword_indices is not other._keyword_indices
        assert first._rvkc_indices is not other._rvkc_indices
        for key, positions in first._keyword_indices.items():
            assert positions is not other._keyword_indices[key]
        first._keyword_indices["TELESCOP"].append(0)
        first._cards[0]._image = "invalid"
        first._cards.pop()
        assert state(other) == expected
        third = fits.getheader(file, ext)
    assert state(third) == state(ORIGINAL(file, ext)) == expected
    assert other["TELESCOP"] == third["TELESCOP"] == "COS"


@pytest.mark.parametrize("dtype", ["u1", ">i2", ">i4", ">i8", ">f4", ">f8"])
@pytest.mark.parametrize("shape", [(1,), (11, 13), (3, 4, 5), (2, 3, 4, 5), (1, 2, 3, 4, 5)])
def test_primary_image_widths_and_axis_counts(tmp_path, dtype, shape):
    path = tmp_path / "image.fits"
    fits.PrimaryHDU(np.zeros(shape, dtype=dtype)).writeto(path)
    before = observe(ORIGINAL, path)
    with SCOPE(), rt.capture_dispatch() as log:
        assert observe(fits.getheader, path) == before
    expected = SLOW if len(shape) > 4 else route("primary")
    assert log == ({expected: 1} if impl._SUPPORTED else {})


@ACTIVE
@pytest.mark.parametrize(
    "extra", [0, 17, 21, 22, 23, 24, 260, 271, 305, 551, 558, 561, 562, 563, 570, 590]
)
def test_boundaries(tmp_path, extra):
    p = tmp_path / "many.fits"
    p.write_bytes(data(extra=extra))
    before = observe(ORIGINAL, p)
    with SCOPE(), rt.capture_dispatch() as log:
        assert observe(fits.getheader, p) == before
    assert log == {(route("primary") if p.stat().st_size <= 16 * 2880 else SLOW): 1}


@pytest.mark.parametrize(
    "scenario",
    [
        "alias",
        "filelike",
        "bytes",
        "wrong-mode",
        "compressed",
        "pathlike",
        "subclass",
        "missing",
        "named",
        "tuple",
        "wild",
        "negative",
        "second",
        "explicit-None",
        "float",
        "bool",
        "numpy",
        "both",
        "explicit-memmap",
        "scale",
        "check",
        "conflict",
        "text-filename",
        "tilde",
        "truncated",
        "table-truncated",
        "primary-truncated",
        "unsigned",
        "filename-colon",
        "path-suffix",
        "folder",
    ],
)
def test_delegation_includes_errors_warnings_and_stream_state(tmp_path, scenario):
    path = tmp_path / "fallback.fits"
    content = data("unsigned" if scenario == "unsigned" else "table")
    if scenario == "truncated":
        content = content[:32]
    if scenario == "table-truncated":
        content = content[:-2880]
    if scenario == "primary-truncated":
        content = data("cube")[:-2880]
    if scenario in ("filename-colon", "path-suffix"):
        path = path.with_name("x:y.fits" if scenario == "filename-colon" else "x.fit")
    path.write_bytes(content)
    if scenario == "compressed":
        import gzip

        path = path.with_suffix(".fits.gz")
        path.write_bytes(gzip.compress(content))
    if scenario == "missing":
        path.unlink()
    if scenario == "folder":
        path = tmp_path / "folder.fits"
        path.mkdir()

    class P(os.PathLike):
        def __fspath__(self):
            return str(path)

    class S(str):
        pass

    def attempt(fn):
        args = {
            "named": ("EVENTS",),
            "tuple": (("EVENTS", 1),),
            "wild": ("*",),
            "negative": (-1,),
            "second": (2,),
            "float": (1.0,),
            "bool": (True,),
            "numpy": (np.int64(1),),
            "both": (1,),
            "unsigned": (1,),
            "table-truncated": (1,),
            "conflict": (0, 1),
        }.get(scenario, ())
        kw = {
            "explicit-None": {"ext": None},
            "explicit-memmap": {"memmap": False},
            "both": {"ext": 1},
            "scale": {"do_not_scale_image_data": False},
            "check": {"checksum": True},
            "text-filename": {"extname": "EVENTS", "extver": 1},
        }.get(scenario, {})
        name = {
            "pathlike": P(),
            "subclass": S(path),
            "bytes": os.fsencode(path),
            "tilde": "~thisisnotahome_/none.fits",
        }.get(scenario, path)
        if scenario == "filelike":
            name = io.BytesIO(content)
            name.seek(5)
        if scenario == "wrong-mode":
            name = path.open("r")
        if scenario == "alias":
            fn = ORIGINAL
        answer = observe(fn, name, *args, **kw)
        if hasattr(name, "closed"):
            pos = name.closed, None if name.closed else name.tell()
            name.close()
            return answer, pos
        return answer

    expected = attempt(ORIGINAL)
    with SCOPE(), rt.capture_dispatch() as log:
        assert attempt(fits.getheader) == expected
    assert log == ({SLOW: 1} if impl._SUPPORTED and scenario != "alias" else {})


@ACTIVE
def test_ownership_restoration_and_saved_bindings(tmp_path, monkeypatch):
    path = tmp_path / "current.fits"
    path.write_bytes(data())
    previous = inspect.signature(ORIGINAL)
    outside = contextvars.Context()

    def call():
        with rt.capture_dispatch() as log:
            h = fits.getheader(path)
            assert h["TELESCOP"] == "COS"
        return log

    with pytest.raises(RuntimeError, match="stop"), SCOPE():
        wrapper = fits.getheader
        assert wrapper is convenience.getheader and wrapper is not ORIGINAL
        assert inspect.signature(wrapper) == previous and inspect.unwrap(wrapper) is ORIGINAL
        saved = contextvars.copy_context()
        with SCOPE():
            assert fits.getheader is wrapper
            assert call() == {route("primary"): 1}
        assert outside.run(call) == {SLOW: 1}
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(contextvars.copy_context().run, call).result() == {SLOW: 1}
        with rt.use_backend("astropy"):
            assert call() == {SLOW: 1}
        with monkeypatch.context() as change:
            change.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            assert call() == {SLOW: 1}
        assert call() == {route("primary"): 1}
        raise RuntimeError("stop")
    assert fits.getheader is convenience.getheader is ORIGINAL
    assert impl._ACTIVE.get() is None and impl.common._HEADER_SCOPE.get() is ORIGINAL
    path.write_bytes(data(value="NEW"))
    assert saved.run(wrapper, path)["TELESCOP"] == "NEW"
    with rt.use_backend("astropy"), SCOPE():
        assert fits.getheader is ORIGINAL
    with ThreadPoolExecutor(1) as pool:

        def secondary():
            with SCOPE():
                return fits.getheader

        assert pool.submit(secondary).result() is ORIGINAL


@ACTIVE
@pytest.mark.parametrize(
    "config", ["lazy_load_hdus", "strip_header_whitespace", *(k for k, _ in impl._DEFAULTS)]
)
def test_settings_and_recovery(tmp_path, config):
    path = tmp_path / "config.fits"
    path.write_bytes(data(value="COS   "))
    new = not getattr(fits.conf, config)
    with SCOPE(), rt.capture_dispatch() as log:
        fits.getheader(path)
        with fits.conf.set_temp(config, new):
            assert observe(fits.getheader, path) == observe(ORIGINAL, path)
        fits.getheader(path)
    assert log == {SLOW: 1, route("primary"): 2}
    with fits.conf.set_temp(config, new), SCOPE():
        assert fits.getheader is ORIGINAL


@ACTIVE
def test_replacement_methods_and_bindings(tmp_path, monkeypatch):
    p = tmp_path / "test.fits"
    p.write_bytes(data())

    def substitute(*a, **kw):
        return fits.Header([("TEST", "outside")])

    with monkeypatch.context() as patch:
        patch.setattr(fits, "getheader", substitute)
        with SCOPE():
            assert fits.getheader(p)["TEST"] == "outside"
            assert convenience.getheader is ORIGINAL
    with SCOPE(), rt.capture_dispatch() as log:
        for module, key in [(_native, "fits_local_header"), (fits, "open")]:
            with monkeypatch.context() as patch:
                patch.setattr(module, key, None)
                assert fits.getheader(p)["EXP_ID"] == "A01"
        with monkeypatch.context() as patch:
            init = fits.Card.__init__
            seen = []

            def record(*args, **kwargs):
                seen.append(1)
                init(*args, **kwargs)

            patch.setattr(fits.Card, "__init__", record)
            assert fits.getheader(p)["TELESCOP"] == "COS" and seen
        fits.getheader(p)
    assert log == {SLOW: 3, route("primary"): 1}
    try:
        with SCOPE():
            convenience.getheader = substitute
            assert fits.getheader(p)["TELESCOP"] == "COS"
        assert convenience.getheader is substitute and fits.getheader is ORIGINAL
    finally:
        convenience.getheader = ORIGINAL


@ACTIVE
@pytest.mark.parametrize("first", [False, True])
def test_header_and_value_scopes_in_both_orders(first, tmp_path):
    path = tmp_path / "mixed.fits"
    path.write_bytes(data("image"))
    value = rt.accelerate_fits_getval
    before = fits.getval
    scopes = (value, SCOPE) if first else (SCOPE, value)
    with ExitStack() as context:
        for fn in scopes:
            context.enter_context(fn())
        with rt.capture_dispatch() as log:
            assert fits.getval(path, "SIMPLE") is True
            assert fits.getval(path, "TELESCOP", 1) == "COS"
            assert fits.getheader(path, 1)["TELESCOP"] == "COS"
        assert log == {
            ("fits.getval", "rust", "card"): 1,
            ("fits.getval", "astropy", "outside primary header domain"): 1,
            route("image"): 2,
        }
    assert fits.getheader is convenience.getheader is ORIGINAL
    assert fits.getval is convenience.getval is before


@ACTIVE
def test_exact_reopen_edits_rename_and_unlink(tmp_path):
    p = tmp_path / "edits.fits"
    current = data("table")
    p.write_bytes(current)
    with SCOPE(), rt.capture_dispatch() as log:
        t = p.stat()
        before = fits.getheader(p, 1)
        p.write_bytes(data("table", value="NEW"))
        os.utime(p, ns=(t.st_atime_ns, t.st_mtime_ns))
        assert fits.getheader(p, 1)["TELESCOP"] == "NEW"
        other = tmp_path / "fresh.fits"
        other.write_bytes(data("image", value="THIRD"))
        other.replace(p)
        assert fits.getheader(p, 1)["TELESCOP"] == "THIRD"
        p.unlink()
        assert observe(fits.getheader, p, 1) == observe(ORIGINAL, p, 1)
        p.write_bytes(data("image", value="LAST"))
        assert fits.getheader(p, 1)["TELESCOP"] == "LAST"
    assert before["TELESCOP"] == "COS" and log == {
        SLOW: 1,
        route("binary table"): 2,
        route("image"): 2,
    }


def test_first_import_within_the_image_scope():
    import subprocess

    code = """
from astropy.io import fits
import rastropy as rt
from rastropy import _native
orig=fits.getheader,fits.getval
original_parser=vars(fits.Header)["fromstring"]
with rt.accelerate_fits(),rt.accelerate_fits_getheader(),rt.accelerate_fits_getval():
    from rastropy import _fits_getheader as mod
    # The general image context changes the parser only on its qualified stack.
    can_read=mod._SUPPORTED and vars(fits.Header)["fromstring"] is original_parser
    assert all((a is not b)==can_read for a,b in zip((fits.getheader,fits.getval),orig))
assert vars(fits.Header)["fromstring"] is original_parser
assert (fits.getheader,fits.getval)==orig
with rt.accelerate_fits_getheader(),rt.accelerate_fits_getval():
    assert all((a is not b)==mod._SUPPORTED for a,b in zip((fits.getheader,fits.getval),orig))
assert (fits.getheader,fits.getval)==orig
"""
    subprocess.run([sys.executable, "-B", "-c", code], check=True)


def test_qualified_runtime_and_direct_reader_bounds():
    if (
        sys.platform == "linux"
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] in ((3, 11), (3, 12), (3, 13))
        and not sysconfig.get_config_var("Py_GIL_DISABLED")
        and sys.byteorder == "little"
        and astropy.__version__ == "7.2.4"
        and np.__version__ == ("2.4.6" if sys.version_info[:2] == (3, 11) else "2.5.5")
    ):
        assert impl._SUPPORTED
    image = data("table")
    fn = _native.fits_local_header
    assert fn(image, len(image), 0)[0] == 0
    assert fn(image, len(image), 1)[0] == 2
    assert fn(image, len(image), 2) is None
    for n in [0, 1, 17, 80, 2879, 2881, len(image) - 1]:
        assert fn(image[:n], len(image), 0) is None
    for v in [-1, 2**100]:
        with pytest.raises(OverflowError):
            fn(image, len(image), v)
        with pytest.raises(OverflowError):
            fn(image, v, 0)


@settings(max_examples=128, deadline=None, derandomize=True)
@given(
    st.sampled_from(("primary", "cube", "image", "empty", "table")),
    st.one_of(
        st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=165),
        st.floats(allow_infinity=False, allow_nan=False, width=64),
        st.integers(-(1 << 61), 1 << 61),
        st.booleans(),
    ),
)
def test_generated_card_state(kind, value):
    with TemporaryDirectory() as folder:
        p = Path(folder) / "fields.fits"
        p.write_bytes(data(kind, value=value))
        idx = int(kind in ("image", "empty", "table"))
        expected = observe(ORIGINAL, p, idx, inspect_result=True)
        with SCOPE():
            assert observe(fits.getheader, p, idx, inspect_result=True) == expected


@pytest.mark.parametrize("change", ["numpy", "astropy", "free_threaded", "changed_source"])
def test_unqualified_installation_keeps_both_module_bindings(change):
    # Make a fresh import for each negative control. Changing version strings
    # here only exercises the guards, never the native path on another stack.
    import subprocess

    code = """
import sys
import sysconfig
import astropy
import numpy as np
from astropy.io import fits
from astropy.io.fits import convenience
import rastropy as rt

before=(fits.getval, fits.getheader, convenience.getval, convenience.getheader)
change=sys.argv[1]
if change=="numpy":
    np.__version__="2.4.6" if sys.version_info[:2] != (3,11) else "2.5.5"
elif change=="astropy":
    astropy.__version__="7.2.3"
elif change=="free_threaded":
    get=sysconfig.get_config_var
    sysconfig.get_config_var=lambda k: 1 if k=="Py_GIL_DISABLED" else get(k)
elif change=="changed_source":
    convenience.__file__=None
assert "rastropy._fits_getval" not in sys.modules
with rt.accelerate_fits_getheader(),rt.accelerate_fits_getval():
    from rastropy import _fits_getheader as h
    assert not h._SUPPORTED and not h.common._SUPPORTED
    assert before==(fits.getval, fits.getheader, convenience.getval, convenience.getheader)
assert before==(fits.getval, fits.getheader, convenience.getval, convenience.getheader)
"""
    subprocess.run([sys.executable, "-B", "-c", code, change], check=True)


@ACTIVE
def test_modified_parser_blocks_both_readers(monkeypatch, tmp_path):
    image = tmp_path / "observed.fits"
    image.write_bytes(data("image"))
    parser = vars(fits.Header)["fromstring"]
    bindings = fits.getheader, fits.getval
    calls = []

    def wrapped(cls, *a, **kw):
        calls.append(cls)
        return parser.__func__(cls, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(fits.Header, "fromstring", classmethod(wrapped))
        with SCOPE(), rt.accelerate_fits_getval(), rt.capture_dispatch() as dispatch:
            assert bindings == (fits.getheader, fits.getval)
            assert fits.getheader(image, 1)["TELESCOP"] == "COS"
            assert fits.getval(image, "SIMPLE") is True
        assert not dispatch and calls
    with SCOPE(), rt.accelerate_fits_getval(), rt.capture_dispatch() as dispatch:
        assert fits.getheader(image, 1)["TELESCOP"] == "COS"
        assert fits.getval(image, "SIMPLE") is True
    assert dispatch == {route("image"): 1, ("fits.getval", "rust", "card"): 1}
