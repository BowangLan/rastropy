"""Differential checks for the two private serialized WCS inputs and public state."""

import copy
import inspect
import pickle
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as r
from rastropy.wcs import WCS as Local


def image(projection="TAN-SIP", order=4, inverse=True):
    h = fits.Header()
    h["NAXIS"] = 2
    h["NAXIS1"], h["NAXIS2"] = 2136, 2078
    h["CTYPE1"], h["CTYPE2"] = "RA---" + projection, "DEC--" + projection
    h["CRPIX1"], h["CRPIX2"] = 1045.5, 1001
    h["CRVAL1"], h["CRVAL2"] = 111.99352504073525, -65.05190277735394
    h["CDELT1"], h["CDELT2"] = -0.005, 0.005
    h["DQUALITY"] = 0
    h["COMMENT"] = "a"
    h["COMMENT"] = "b"
    if projection.endswith("-SIP"):
        for n, name in enumerate(("A", "B", "AP", "BP")[: 4 if inverse else 2]):
            h[name + "_ORDER"] = order
            h[name + "_1_1"] = (-1) ** n * 1.25e-8
            h[name + "_0_" + str(order)] = (-1) ** n * 1.5e-32
    return h


def bits(value):
    if value is not None:
        return value.dtype.str, value.shape, value.tobytes()


def sip_bits(sip):
    if sip is not None:
        return [bits(getattr(sip, k)) for k in ("crpix", "a", "b", "ap", "bp")]


def constructor_bytes(s):
    initial = fits.Header.fromstring(s)
    WCS._remove_sip_kw(initial)
    final = fits.Header.fromstring(s)
    sip = WCS(naxis=2)._read_sip_kw(final, wcskey=" ")
    WCS._remove_sip_kw(final)
    probe, raw, shape, center, polynomials = r._native.wcs_header(s.encode())
    assert probe == initial.tostring().rstrip().encode()
    assert raw == final.tostring().replace("END".ljust(80), "").encode()
    assert list(shape) == [final.get("NAXIS1", 0), final.get("NAXIS2", 0)]
    assert bits(np.asarray(center)) == bits(np.asarray([final["CRPIX1"], final["CRPIX2"]], float))
    if sip is None:
        assert polynomials == [None] * 4
    else:
        assert list(map(bits, polynomials)) == sip_bits(sip)[1:]


@pytest.mark.parametrize("cards", [33, 34, 35, 36, 37, 69, 70, 71, 72, 73])
@pytest.mark.parametrize("projection", ["TAN", "SIN", "TAN-SIP"])
def test_terminal_end_and_block_padding(cards, projection):
    h = image(projection)
    retained = sum(not c.startswith(("A_", "B_", "AP_", "BP_")) for c in h)
    for i in range(cards - retained):
        h["HISTORY"] = str(i)
    s = h.tostring()
    for raw in [s, s.rstrip(), h.tostring(padding=False)]:
        constructor_bytes(raw)


@settings(max_examples=64, deadline=None, derandomize=True)
@given(
    st.integers(2, 9),
    st.booleans(),
    st.integers(0, 2**32 - 1),
    st.floats(allow_nan=False, allow_infinity=False, width=64),
)
def test_shuffled_sparse_arrays_and_decimal_values(order, inverse, seed, number):
    h = image(order=order, inverse=inverse)
    h["B_ORDER"] = 9
    h["B_8_1"] = number
    h["A_0_0"] = -0.0
    h["A_DMAX"] = 0.123
    rng = np.random.default_rng(seed)
    cards = [str(h.cards[int(i)]) for i in rng.permutation(len(h))]
    s = "".join(cards) + "END"
    constructor_bytes(s)


def state(w):
    xy = np.array([[1.5, 0.5], [1045, 1001], [2136, 2078]])
    world = w.all_pix2world(xy, 0)
    return (
        vars(w).copy(),
        w.pixel_shape,
        w.array_shape,
        w.to_header(relax=True).tostring(),
        sip_bits(w.sip),
        bits(w.calc_footprint()),
        bits(world),
        bits(w.all_world2pix(world, 0)),
    )


@pytest.mark.parametrize("projection", ["TAN", "SIN", "TAN-SIP"])
@pytest.mark.parametrize("source", ["bytes", "str", "short", "header", "hdus"])
@pytest.mark.parametrize("cls", [WCS, Local])
def test_public_state_and_ownership(cls, projection, source):
    h = image(projection)
    h["DATE-OBS"] = "2018-07-25T19:29:42"
    serialized = h.tostring()
    expected = None
    for factory, ctx in [
        (WCS, nullcontext),
        (cls, r.accelerate_wcs_headers if cls is WCS else nullcontext),
    ]:
        header = fits.Header.fromstring(serialized)
        src = {"bytes": serialized.encode(), "str": serialized, "short": serialized.rstrip()}.get(
            source, header
        )
        options = {"fobj": fits.HDUList([fits.PrimaryHDU()])} if source == "hdus" else {}
        with ctx(), r.capture_dispatch() as calls, warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            first = factory(src, **options)
            second = factory(header=src, **options)
        assert type(first) is factory
        assert header.tostring() == serialized
        original = state(second)
        assert original == state(first)
        assert first.wcs.compare(second.wcs)
        assert state(copy.deepcopy(first)) == original
        first.wcs.crpix[1] = -1
        if first.sip is not None:
            first.sip.b[1, 1] = -2e-7
        assert state(second) == original
        result = (original, [(x.category, str(x.message)) for x in caught])
        if expected is None:
            expected = result
            assert not calls
        else:
            assert result == expected
            assert calls["wcs.init", "rust", "SIP" if first.sip else "image"] == 2
            assert type(pickle.loads(pickle.dumps(second))) is cls


@pytest.mark.parametrize("fix", [True, False])
@pytest.mark.parametrize("do_set", [True, False])
@pytest.mark.parametrize("preserve", [True, False])
def test_implicit_dimensions_and_options(fix, do_set, preserve):
    h = image(inverse=False, order=9)
    del h["NAXIS*"]
    options = dict(fix=fix, _do_set=do_set, preserve_units=preserve)
    ref = WCS(h, **options)
    with r.capture_dispatch() as calls:
        local = Local(h, **options)
    assert calls["wcs.init", "rust", "SIP"] == 1
    assert vars(local) == vars(ref)
    assert local.pixel_shape == ref.pixel_shape is None
    assert local.wcs.compare(ref.wcs) and sip_bits(local.sip) == sip_bits(ref.sip)


def outcome(factory, h, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            obj = factory(h, **kwargs)
            result = (obj.to_header(relax=True).tostring(), sip_bits(obj.sip), vars(obj))
        except Exception as exc:
            result = (type(exc), str(exc))
        return (result, [(w.category, str(w.message)) for w in caught])


@pytest.mark.parametrize(
    "key,value",
    [
        ("B_ORDER", None),
        ("AP_ORDER", None),
        ("CRPIX1", None),
        ("NAXIS", 1),
        ("NAXIS1", 0),
        ("NAXIS2", None),
        ("NAXIS3", 3),
        ("CTYPE1", "RA---TAN"),
        ("CTYPE2", "DEC--AIT"),
        ("A_ORDER", 10),
        ("A_5_1", 2.0),
        ("B_1_1A", 1.0),
        ("A_1_1", "oops"),
        ("CRPIX1", "2.5"),
        ("CDELT3", 1.0),
        ("PV1_5", 0.01),
        ("CPDIS1", "LOOKUP"),
        ("D2IM1", "EXTVER: 1"),
        ("DQ1", "LOOKUP"),
        ("B_1_1", "duplicate"),
        ("A_ORDER", 0),
        ("LONGNAME", 95 * "a"),
    ],
)
def test_delegate_failures_warnings_and_declarations(key, value):
    h = image()
    if value is None:
        del h[key]
    elif value == "duplicate":
        h.append((key, 0.0))
    else:
        h[key] = value
    ref = outcome(WCS, h.copy())
    with r.capture_dispatch() as calls, r.accelerate_wcs_headers():
        assert outcome(WCS, h.copy()) == ref
        assert outcome(Local, h.copy()) == ref
    assert not calls


def test_core_failures_and_nonstandard_calls():
    h = image()
    h["CDELT1"] = 0
    assert r._native.wcs_header(h.tostring().encode()) is not None
    ref = outcome(WCS, h)
    assert issubclass(ref[0][0], Exception)
    assert outcome(Local, h) == ref
    for options in [dict(fobj=1), dict(naxis=1), dict(fix=0), dict(key="P"), dict(relax=1)]:
        with r.capture_dispatch() as calls:
            assert outcome(Local, h, **options) == outcome(WCS, h, **options)
        assert not calls


@pytest.mark.parametrize(
    "key,value",
    [
        ("RADECSYS", "FK5"),
        ("PC001001", 1),
        ("CRVAL1", "unknown"),
        ("DATE-OBS", 3),
        ("CUNIT1", 0),
        ("CROTA2", False),
        ("TIMESYS", 0),
        ("TIMEPIXR", -0.1),
        ("TIMEPIXR", 1.25),
        ("WCSNAMEP", "PHYSICAL"),
    ],
)
def test_rejected_core_card_preserves_warning_origin_and_module_filter(key, value):
    # The alternative name only warns when it cannot inherit image axes.
    h = fits.Header({"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRPIX1": 1, "CRPIX2": 1})
    h[key] = value
    assert r._native.wcs_header(h.tostring().encode()) is None
    records = []
    for cls, ctx in [(WCS, nullcontext), (Local, nullcontext), (WCS, r.accelerate_wcs_headers)]:
        with ctx(), r.capture_dispatch() as calls, warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cls(h)
            records.append([(w.filename, w.lineno, w.category, str(w.message)) for w in caught])
            warnings.filterwarnings(
                "error", category=FITSFixedWarning, module=r"^astropy\.wcs\.wcs$"
            )
            with pytest.raises(FITSFixedWarning) as error:
                cls(h)
            assert records[-1][0][3] == str(error.value)
            assert not calls
    assert records[0] == records[1] == records[2]


@pytest.mark.parametrize("position", [0, 0.5, 1])
def test_valid_time_pixel_and_physical_axes(position):
    h = image()
    h["TIMEPIXR"] = position
    h["WCSNAMEP"] = "PHYSICAL"
    h["WCSAXESP"] = 2
    with r.capture_dispatch() as calls:
        assert state(WCS(h)) == state(Local(h))
    assert calls["wcs.init", "rust", "SIP"] == 1


def test_noncanonical_raw_and_size_cap():
    h = image().tostring().rstrip().encode()
    for s in (
        h[:-1],
        h + b" ",
        b"\x00" + h,
        h.replace(b"CRPIX", b"crpix"),
        b" " * 80 + h,
        b"HISTORY ".ljust(80) * 4096 + h,
        h.replace(b"TAN-SIP", b"TAN    "),
    ):
        assert r._native.wcs_header(s) is None
    minimal = image("SIN").tostring(padding=False).encode()
    limit = b"COMMENT ".ljust(80) * (4096 - len(minimal) // 80) + minimal
    assert r._native.wcs_header(limit) is not None
    assert r._native.wcs_header(limit + b" ") is None


def test_reference_serialization_runs_once_on_decline():
    h = image("AIT")
    seen = []
    original = sys.getprofile()

    def count(frame, event, arg):
        if (
            event == "call"
            and frame.f_code is fits.Header.tostring.__code__
            and frame.f_locals["self"] is h
        ):
            seen.append(True)

    try:
        sys.setprofile(count)
        Local(h)
    finally:
        sys.setprofile(original)
    assert len(seen) == 1


def test_scopes_guards_and_restoration(monkeypatch):
    class Custom(Local):
        pass

    h = image()
    init = WCS.__init__
    assert inspect.signature(Local) == inspect.signature(WCS)
    with pytest.raises(LookupError), r.capture_dispatch() as calls, r.accelerate_wcs_headers():
        with r.accelerate_wcs_headers():
            WCS(h)
        Context().run(WCS, h)
        Custom(h)
        with r.use_backend("astropy"):
            WCS(h)
            Local(h)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(Local, h).result()
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(lambda: r.accelerate_wcs_headers().__enter__()).result()
        raise LookupError
    assert calls == {("wcs.init", "rust", "SIP"): 1}
    assert WCS.__init__ is init
    with fits.conf.set_temp("strip_header_whitespace", False), r.capture_dispatch() as calls:
        Local(h)
        assert not calls
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with r.capture_dispatch() as calls:
        Local(h)
        assert not calls
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION")
    monkeypatch.setattr(WCS, "_read_sip_kw", lambda *a, **kw: None)
    with r.capture_dispatch() as calls:
        assert Local(h).sip is None and not calls
