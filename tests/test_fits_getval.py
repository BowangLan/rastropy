"""Scalar keyword parity on public Astropy functions, including mutation and errors."""

import contextvars
import inspect
import io
import os
import sys
import sysconfig
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_getval as impl
from rastropy import _native

ORIGINAL = fits.getval
SCOPE = rt.accelerate_fits_getval
ACTIVE = pytest.mark.skipif(not impl._SUPPORTED, reason="requires the pinned reader")
SLOW = ("fits.getval", "astropy", "outside primary header domain")


def fast(reason="text"):
    return ("fits.getval", "rust", reason)


def contents(value="G235M", *, n=0):
    primary = fits.PrimaryHDU()
    header = primary.header
    header["GRATING"] = value
    header["ZERO"] = -0.0
    header["ENABLED"] = False
    header["COUNT"] = -123
    header["PIX-1"] = "  A/12"
    header["A_B"] = "   "
    header["A1"] = "new"
    for i in range(n):
        header[f"K{i}"] = i
    return header.tostring().encode("ascii")


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "example.fits"
    path.write_bytes(contents())
    return path


def observe(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn(*args, **kwargs)
        except Exception as e:
            result = ("error", type(e), e.args, str(e))
        else:
            if type(value) is float:
                result = (float, value.hex())
            elif isinstance(value, (str, bool, int, complex)) or value is None:
                result = (type(value), value)
            else:
                result = (type(value), list(value))
        return result, [(r.category, str(r.message)) for r in seen]


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize(
    ("keyword", "route"),
    [
        ("SIMPLE", "card"),
        ("BITPIX", "card"),
        ("NAXIS", "card"),
        ("EXTEND", "card"),
        ("GRATING", "text"),
        ("grating", "text"),
        ("A_B", "text"),
        ("PIX-1", "text"),
        ("a1", "text"),
        ("enabled", "card"),
        ("zero", "card"),
        ("COUNT", "card"),
        ("ABSENT", "missing"),
        ("none", "missing"),
    ],
)
@pytest.mark.parametrize(("args", "kwargs"), [((), {}), ((0,), {}), ((), {"ext": 0})])
def test_observe_primary(image, keyword, route, args, kwargs, fixed):
    for filename in [image, str(image)]:
        expected = observe(ORIGINAL, filename, keyword, *args, **kwargs)
        with SCOPE(assume_immutable=fixed), rt.capture_dispatch() as log:
            for _ in range(2):
                assert observe(fits.getval, filename, keyword, *args, **kwargs) == expected
            assert log == ({fast(route): 2} if impl._SUPPORTED else {})
        assert fits.getval is convenience.getval is ORIGINAL
    assert image.read_bytes() == contents()


@pytest.mark.parametrize(
    ("key", "args", "kwargs"),
    [
        (" grating ", (), {}),
        ("grating*", (), {}),
        ("", (), {}),
        ("COMMENT", (), {}),
        ("HISTORY", (), {}),
        ("END", (), {}),
        ("CONTINUE", (), {}),
        ("HIERARCH", (), {}),
        ("Å", (), {}),
        ("AXIS.1", (), {}),
        ("9CHARSNOW", (), {}),
        (0, (), {}),
        (-1, (), {}),
        (("grating", 0), (), {}),
        ("GRATING", (True,), {}),
        ("GRATING", (np.int32(0),), {}),
        ("GRATING", (1,), {}),
        ("GRATING", (0,), {"ext": 1}),
        ("GRATING", (), {"ext": "SCI"}),
        ("GRATING", (), {"extname": "SCI"}),
        ("GRATING", (), {"ignore_missing_end": True}),
        ("GRATING", (), {"memmap": True}),
        ("GRATING", (), {"do_not_scale_image_data": False}),
        ("GRATING", (), {"checksum": True}),
    ],
)
def test_fallback_query(image, key, args, kwargs):
    expected = observe(ORIGINAL, image, key, *args, **kwargs)
    with SCOPE(), rt.capture_dispatch() as log:
        assert observe(fits.getval, image, key, *args, **kwargs) == expected
        assert log == ({SLOW: 1} if impl._SUPPORTED else {})


@pytest.mark.parametrize(
    "scheme",
    [
        "buffer",
        "handle",
        "compressed",
        "extension",
        "missing",
        "directory",
        "pathlike",
        "name",
        "colon",
        "subclass",
    ],
)
def test_nonstandard_input(image, scheme):
    class Pathish(os.PathLike):
        def __fspath__(self):
            return str(image)

    class Name(str):
        pass

    if scheme == "compressed":
        image = image.with_suffix(".fits.gz")
        fits.PrimaryHDU().writeto(image)
    if scheme == "extension":
        hdu = fits.ImageHDU(data=np.arange(3), name="SCI")
        hdu.header["GRATING"] = "other"
        fits.HDUList([fits.PrimaryHDU(), hdu]).writeto(image, overwrite=True)

    def attempt(fn):
        name = image
        args = ("GRATING",)
        if scheme == "buffer":
            name = io.BytesIO(image.read_bytes())
        if scheme == "handle":
            name = image.open("rb")
        if scheme == "extension":
            args = ("GRATING", ("SCI", 1))
        if scheme == "missing":
            name = image.with_name("absent.fits")
        if scheme == "directory":
            name = image.with_name("folder.fits")
            name.mkdir(exist_ok=True)
        if scheme == "pathlike":
            name = Pathish()
        if scheme == "subclass":
            name = Name(str(name))
        if scheme in {"name", "colon"}:
            name = image.with_name("file.fts" if scheme == "name" else "foo:bar.fits")
            name.write_bytes(image.read_bytes())
        result = observe(fn, name, *args)
        if hasattr(name, "closed"):
            state = (name.closed, None if name.closed else name.tell())
            name.close()
            return result, state
        return result

    expected = attempt(ORIGINAL)
    with SCOPE(), rt.capture_dispatch() as events:
        assert attempt(fits.getval) == expected
    assert events == ({SLOW: 1} if impl._SUPPORTED else {})


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"abc",
        b" " * 2880,
        contents()[:117],
        contents()[:-1],
        contents().replace(b"END     ", b"        "),
        contents().replace(b"END     ", b"END XYZ "),
        contents().replace(b"GRATING ", b"grating "),
        contents().replace(b"GRATING ", b"AB C    "),
        contents().replace(b"PIX-1   ", b"PCOUNT  "),
        contents().replace(b"GRATING ", b"BSCALE  "),
        contents()[:-1] + b"X",
        contents()[:-1] + b"\0",
        contents("quoted 'value'"),
        contents("field: 0.1"),
        contents("ab&"),
        contents("x" * 256),
        contents().replace(b"G235M", b"G\x8123M"),
        contents().replace(b"BITPIX  =                    8", b"BITPIX  =                   16"),
        contents().replace(b"NAXIS   =                    0", b"NAXIS   =                    1"),
        contents(n=580),
    ],
    ids=lambda d: f"length-{len(d)}",
)
def test_damaged_or_unqualified_layout(image, data):
    image.write_bytes(data)
    ref = observe(ORIGINAL, image, "GRATING")
    with SCOPE(), rt.capture_dispatch() as events:
        assert observe(fits.getval, image, "GRATING") == ref
    assert events == ({SLOW: 1} if impl._SUPPORTED else {})
    assert image.read_bytes() == data


@ACTIVE
def test_duplicate_names_and_unit_boundaries(image):
    for count in (0, 23, 24, 25, 26, 274, 275, 276, 277, 278, 562, 563):
        header = fits.Header.fromstring(contents(n=count))
        header.append(("GRATING", "second"), end=True)
        header.add_history("GRATING = 'no'")
        image.write_bytes(header.tostring().encode("ascii"))
        with SCOPE(), rt.capture_dispatch() as log:
            assert fits.getval(image, "grating") == ORIGINAL(image, "grating") == "G235M"
            assert fits.getval(image, ("GRATING", 1)) == "second"
        assert log == ({fast(): 1, SLOW: 1} if count <= 562 else {SLOW: 2})


@ACTIVE
@pytest.mark.parametrize("fixed", [True, False])
def test_live_edits_rename_deletion_and_mtime(image, fixed):
    old = image.stat()
    with SCOPE(assume_immutable=fixed), rt.capture_dispatch() as routes:
        assert fits.getval(image, "GRATING") == "G235M"
        image.write_bytes(contents("PRISM"))
        os.utime(image, ns=(old.st_atime_ns, old.st_mtime_ns))
        # A changed ctime normally invalidates the optional cache. Do not
        # assume nanosecond timestamp resolution on every test filesystem.
        if not fixed or image.stat().st_ctime_ns != old.st_ctime_ns:
            assert fits.getval(image, "GRATING") == ORIGINAL(image, "GRATING") == "PRISM"
        other = image.with_name("new.fits")
        other.write_bytes(contents("G140M"))
        other.replace(image)
        assert fits.getval(image, "GRATING") == "G140M"
        image.unlink()
        assert observe(fits.getval, image, "GRATING") == observe(ORIGINAL, image, "GRATING")
        image.write_bytes(contents("G395M", n=40))
        assert fits.getval(image, "GRATING") == "G395M"
        assert routes[SLOW] == 1 and routes[fast()] >= 3
    assert fits.getval is ORIGINAL


@ACTIVE
def test_exact_rechecks_contents_even_with_identical_metadata(image, monkeypatch):
    saved = os.stat
    identity = image.stat()

    def stat(name, *args, **kwargs):
        if name == str(image):
            return identity
        return saved(name, *args, **kwargs)

    with SCOPE(), monkeypatch.context() as patch:
        patch.setattr(os, "stat", stat)
        for value in ["G235M", "G235H", "G140M", "G140H", "G235M"]:
            image.write_bytes(contents(value))
            assert fits.getval(image, "GRATING") == value


@ACTIVE
def test_bounded_cache_lifetime_and_reuse(tmp_path):
    paths = [tmp_path / f"file-{i}.fits" for i in range(impl._MAX_HEADERS + 1)]
    for i, path in enumerate(paths):
        path.write_bytes(contents(str(i)))
    with SCOPE(assume_immutable=True), rt.capture_dispatch() as log:
        bound = fits.getval
        cache = inspect.getclosurevars(bound).nonlocals["cache"]
        assert cache == {}
        for i, path in enumerate(paths):
            assert bound(path, "GRATING") == str(i)
            entry = cache[str(path)]
            assert bound(path, "ENABLED") is False
            assert cache[str(path)] is entry
            assert len(cache) <= impl._MAX_HEADERS
        assert str(paths[0]) not in cache
        assert bound(paths[0], "GRATING") == "0"
        assert str(paths[1]) not in cache
        assert log == {fast(): len(paths) + 1, fast("card"): len(paths)}
    assert cache == {} and inspect.getclosurevars(bound).nonlocals["reader"] is None
    paths[0].write_bytes(contents("EXIT"))
    assert bound(paths[0], "GRATING") == "EXIT"


@ACTIVE
def test_scope_ownership_fallback_and_restoration(image, monkeypatch):
    before = inspect.signature(ORIGINAL)
    parent = contextvars.Context()
    with pytest.raises(RuntimeError, match="unwind"), SCOPE():
        wrapper = fits.getval
        assert inspect.signature(wrapper) == before
        assert wrapper is convenience.getval and wrapper is not ORIGINAL
        assert inspect.unwrap(wrapper) is ORIGINAL
        with SCOPE(assume_immutable=True):
            assert fits.getval is wrapper

        def attempt():
            with rt.capture_dispatch() as log:
                assert fits.getval(filename=image, keyword="GRATING") == "G235M"
            return log

        assert attempt() == {fast(): 1}
        assert parent.run(attempt) == {SLOW: 1}
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(contextvars.copy_context().run, attempt).result() == {SLOW: 1}
        with rt.use_backend("astropy"):
            assert attempt() == {SLOW: 1}
        with monkeypatch.context() as p:
            p.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            assert attempt() == {SLOW: 1}
        assert attempt() == {fast(): 1}
        with rt.capture_dispatch() as log:
            assert ORIGINAL(image, "GRATING") == "G235M"
            assert log == {}
        saved = contextvars.copy_context()
        raise RuntimeError("unwind")
    assert fits.getval is ORIGINAL and convenience.getval is ORIGINAL
    assert impl._ACTIVE.get() is None
    with rt.capture_dispatch() as events:
        assert saved.run(wrapper, image, "GRATING") == "G235M"
        assert events == {}
    with rt.use_backend("astropy"), SCOPE():
        assert fits.getval is ORIGINAL
    with pytest.raises(TypeError, match="bool"), SCOPE(assume_immutable=1):
        pass


@ACTIVE
@pytest.mark.parametrize("config", ["lazy_load_hdus", "strip_header_whitespace"])
def test_scope_tracks_configuration(image, config):
    with SCOPE(assume_immutable=True), rt.capture_dispatch() as events:
        assert fits.getval(image, "GRATING") == "G235M"
        with fits.conf.set_temp(config, False):
            assert observe(fits.getval, image, "GRATING") == observe(ORIGINAL, image, "GRATING")
        assert fits.getval(image, "GRATING") == "G235M"
    assert events == {fast(): 2, SLOW: 1}
    with fits.conf.set_temp(config, False), SCOPE():
        assert fits.getval is ORIGINAL


@ACTIVE
def test_respect_foreign_replacements(image, monkeypatch):
    def substitute(*args, **kwargs):
        return fits.Header([("GRATING", "external")])

    with SCOPE(), rt.capture_dispatch() as log:
        with monkeypatch.context() as m:
            m.setattr(convenience, "getheader", substitute)
            assert fits.getval(image, "GRATING") == "external"
        with monkeypatch.context() as m:
            m.setattr(_native, "PrimaryHeader", None)
            assert fits.getval(image, "GRATING") == "G235M"
        assert fits.getval(image, "GRATING") == "G235M"
        assert log == {SLOW: 2, fast(): 1}
    try:
        with SCOPE():
            fits.getval = substitute
        assert fits.getval is substitute and convenience.getval is ORIGINAL
    finally:
        fits.getval = ORIGINAL
    with monkeypatch.context() as m:
        m.setattr(fits, "getval", substitute)
        with SCOPE():
            assert fits.getval is substitute


@settings(deadline=None, max_examples=150, derandomize=True)
@given(
    st.one_of(
        st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=130),
        st.integers(-(1 << 61), 1 << 61),
        st.floats(allow_nan=False, allow_infinity=False, width=64),
        st.booleans(),
    )
)
def test_scalar_values(value):
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as folder:
        path = Path(folder) / "case.fits"
        path.write_bytes(contents(value))
        reference = observe(ORIGINAL, path, "grating")
        with SCOPE():
            assert observe(fits.getval, path, "grating") == reference
        with SCOPE(assume_immutable=True):
            assert observe(fits.getval, path, "grating") == reference
            assert observe(fits.getval, path, "grating") == reference


def test_qualified_runtime_selects_fresh_reader(image):
    if (
        sys.platform == "linux"
        and sys.byteorder == "little"
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] in ((3, 11), (3, 12), (3, 13))
        and not sysconfig.get_config_var("Py_GIL_DISABLED")
    ):
        import astropy

        if (
            np.__version__ == ("2.4.6" if sys.version_info[:2] == (3, 11) else "2.5.5")
            and astropy.__version__ == "7.2.4"
        ):
            assert impl._SUPPORTED
    reader = _native.PrimaryHeader()
    assert reader.snapshot("FOO") is None
    assert (
        reader.lookup(image.read_bytes(), "GRATING") == reader.snapshot("GRATING") == (1, "G235M")
    )
    assert reader.lookup(b"X" * 2880, "GRATING") is None
    assert reader.lookup(image.read_bytes(), "Å") is None
    assert reader.lookup(image.read_bytes(), "X" * 9) is None


@ACTIVE
@pytest.mark.parametrize(
    "card",
    [
        "        = 'LABEL   '",
        "COMMENT = 'LABEL   '",
        "HISTORY = 'LABEL   '",
        "COMMENT OBJECT  = 'bad     '",
        "END_    =                    7",
        "END0    =                    8",
        "EXT     = '   slash// / ' / blah",
        "COUNT   =        1.234567D+005 / exponent",
        "COUNT   =                   0D / bad exponent",
        "COUNT   =                   TT / bad logical",
        "COUNT   =                   .4 / no leading digit",
        "COUNT   =                   -0 / negative zero",
        "FIELD   = 'ABC:1234' / ordinary",
    ],
)
def test_card_syntax_and_commentary(image, card):
    data = contents()
    image.write_bytes(data[: 4 * 80] + card.ljust(80).encode("ascii") + data[4 * 80 : -80])
    for key in ("GRATING", "END_", "END0", "EXT", "COUNT", "FIELD", "LABEL"):
        expected = observe(ORIGINAL, image, key)
        with SCOPE(), rt.capture_dispatch() as log:
            assert observe(fits.getval, image, key) == expected
        assert sum(log.values()) == 1 and SLOW not in log
