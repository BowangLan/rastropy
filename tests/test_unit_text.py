"""Unit grammar, diagnostics and mutable state relative to the installed Astropy."""

import itertools
import json
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path

import astropy
import astropy.units as u
import numpy as np
import pytest
from astropy.io import fits
from astropy.table import Table
from astropy.units.format import FITS, Generic

import rastropy as rt
from rastropy import _native as native

pytestmark = pytest.mark.skipif(astropy.__version__ != "7.2.4", reason="locked unit grammar")
FORMATS = ("generic", "fits")


@pytest.fixture(autouse=True)
def baseline(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    before = [(c._do_parse, c._did_you_mean_units) for c in (Generic, FITS)]
    registry = u.get_current_unit_registry()
    yield
    assert before == [(c._do_parse, c._did_you_mean_units) for c in (Generic, FITS)]
    assert registry is u.get_current_unit_registry()


def snapshot(unit):
    attrs = tuple(vars(unit))
    if type(unit) is u.UnrecognizedUnit:
        return type(unit), attrs, unit.name, repr(unit)
    if not isinstance(unit, u.UnitBase):
        return type(unit), attrs, repr(unit)
    return (
        type(unit),
        attrs,
        type(unit.scale),
        repr(unit.scale),
        tuple(map(id, unit.bases)),
        [(type(p), repr(p)) for p in unit.powers],
        str(unit),
        repr(unit),
        str(unit.decompose()),
        hash(unit),
    )


def observe(text, fmt, strict="raise"):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = u.Unit(text, format=fmt, parse_strict=strict)
        except Exception as e:
            state = type(e), str(e), getattr(e, "__notes__", None), type(e.__cause__)
        else:
            state = snapshot(result)
        return state, [(w.category, str(w.message), w.filename, w.lineno) for w in seen]


def compare(text, fmt, strict="raise"):
    # Warm any shared named-unit caches before comparing per-call attributes.
    observe(text, fmt, strict)
    expected = observe(text, fmt, strict)
    with rt.capture_dispatch() as calls, rt.accelerate_unit_parsing():
        for _ in range(2):
            assert observe(text, fmt, strict) == expected, (text, fmt, strict)
    return calls


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize(
    "text",
    [
        "cm2",
        "  GeV / cm3  ",
        "cm**-2 s-1",
        "kg*m^2/(s**2 Hz)",
        "m / s K",
        "m0",
        "m**(+1)",
        "m m-1",
        "/s",
        "/(cm2 s)",
        "s-1",
        "m / (s cm2)",
        "MeV-1 sr-1",
        "W * m^2 / (s**(-2) Hz)",
        "10**(-17) erg / (Angstrom cm2 s)",
        "10**3 km",
        "10+3 km",
        "10-17 erg cm-2 s-1",
        b"Jy / sr",
        "s**99",
        "m**-99",
        "m-1 s**2 m2 s-2",
        "s**(0)",
        "m / m",
    ],
)
def test_products(text, fmt):
    assert compare(text, fmt)[("units.parse", "rust", fmt)] == 2


@pytest.mark.parametrize(
    "text",
    [
        "1 / s",
        "1/(cm2 s TeV)",
        "1 / (m2 s TeV sr)",
        "1e-17 erg / (Angstrom cm2 s)",
        "1.25e+6 km/s",
        "1E-9 / (s m2)",
        "1 km",
    ],
)
def test_generic_factors(text):
    assert compare(text, "generic")[("units.parse", "rust", "generic")] == 2
    assert not compare(text, "fits")[("units.parse", "rust", "fits")]


@pytest.mark.parametrize("strict", ["raise", "warn", "silent", "invalid"])
@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize(
    "text",
    [
        "pixels",
        "nanomaggies",
        "e-/s",
        "BJD - 2454833",
        "kilomters",
        "detector",
        "bad²",
        "km / s / Mpc",
        "s**(1/2)",
        "m**",
        "m2.0",
        "m**+ 2",
        "m**(-)",
        "s**1000",
        "m /",
        "cm / (1 / s)",
        "m / Å",
        "Jy, K",
        "sqrt(m)",
        "log(MHz)",
        "1 / s m",
        "1 (m)",
        "-1e-7 Jy",
        "0e2 km",
        "10**4.5 m",
        "kΩ",
        "µm",
        "km²",
        "deg C",
        " ",
        b"\xff",
    ],
)
def test_failures_and_reference_syntax(text, fmt, strict):
    compare(text, fmt, strict)


def test_literature_literals():
    path = Path(__file__).resolve().parents[1] / "docs/benchmarks/development299/literals.json"
    examples = json.loads(path.read_text())
    hits = 0
    for _, _, _, literal in examples:
        hits += compare(literal, "generic")[("units.parse", "rust", "generic")] > 0
    assert len(examples) == 102 and hits >= 60


def test_live_registry_aliases_and_previous_failure():
    custom = u.def_unit("trialFlux")
    with rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        assert type(u.Unit("trialFlux / s", parse_strict="silent")) is u.UnrecognizedUnit
        with u.add_enabled_units([custom]):
            assert any(b is custom for b in u.Unit("trialFlux / s").bases)
            with u.add_enabled_aliases({"nativeAlias": u.m}):
                assert u.Unit("nativeAlias / s") == u.m / u.s
            with pytest.raises(ValueError, match="nativeAlias"):
                u.Unit("nativeAlias / s")
        with pytest.raises(ValueError, match="trialFlux"):
            u.Unit("trialFlux / s")
        assert calls[("units.parse", "astropy", "reference")] >= 5
        assert calls[("units.suggest", "rust", "character bound")] >= 2


def test_aliases_and_mutations_are_call_local():
    with rt.accelerate_unit_parsing():
        a = u.Unit("GeV / cm3")
        b = u.Unit("GeV / cm3")
        assert a is not b and a.bases is not b.bases and a.powers is not b.powers
        a.bases.clear()
        a.powers[:] = [0]
        assert snapshot(b) == snapshot(u.Unit("GeV / cm3"))
        assert u.Unit("m") is u.m


def test_dictionary_identity_and_suggestion_invalidation():
    class Hostile(str):
        def __eq__(self, other):
            raise AssertionError("equality must never run")

    assert not native.unit_keys_match(("abc",), (Hostile("abc"),))
    assert not native.unit_keys_match(("m", "s"), ("s", "m"))
    assert native.unit_keys_match((), ())
    with rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        original = Generic._did_you_mean_units("trialFluxs")
        assert Generic._did_you_mean_units("trialFluxs") == original
        with u.add_enabled_units([u.def_unit("trialFlux")]):
            assert Generic._did_you_mean_units("trialFluxs") == "Did you mean trialFlux?"
        assert Generic._did_you_mean_units("trialFluxs") == original
        assert calls[("units.suggest", "rust", "same registry")] == 1
        assert calls[("units.suggest", "rust", "character bound")] == 3


def test_caps_and_invalid_inputs():
    assert native.unit_expression("m " * 16, False)
    for text in ("m " * 17, "m" * 257, "m\u00b2", "()", "1e-100 km", "m***3", "m0s"):
        assert native.unit_expression(text, False) is None
    assert native.unit_expression("m" * 256, True)
    assert native.unit_candidates("x" * 128, ["x" * 128]) == [0]
    assert native.unit_candidates("x", ["x"] * 8192) == list(range(8192))
    for s, keys in [
        ("", []),
        ("x" * 129, []),
        ("ñ", []),
        ("x", [None]),
        ("x", ["ß" * 130]),
        ("x", ["x"] * 8193),
        ("x", ["\ud800"]),
    ]:
        assert native.unit_candidates(s, keys) is None


def test_suggestion_cutoff_including_case_variants_and_singulars():
    import difflib

    words = ["".join(p) for n in range(1, 7) for p in itertools.product("abs", repeat=n)]
    words += ["AbS", "ABS", "áb", "ß", "αlpha", "kelvin", "Kelvin"]
    lower = [w.lower() for w in words]
    for word in ("as", "bs", "abs", "aaba", "aaaaa", "aaabbb", "alpha", "kelvn", "kelvins"):
        matches = {
            i
            for i, w in enumerate(lower)
            if difflib.SequenceMatcher(None, w, word).ratio() >= 0.8 or word.removesuffix("s") == w
        }
        assert matches <= set(native.unit_candidates(word, lower))


def test_scope_backend_disable_thread_and_unwind(monkeypatch):
    original = Generic._do_parse
    with pytest.raises(RuntimeError, match="unwind"), rt.capture_dispatch() as calls:
        with rt.accelerate_unit_parsing():
            assert threading.current_thread() is threading.main_thread()
            with rt.accelerate_unit_parsing():
                assert u.Unit("km / s") == u.km / u.s
            with rt.use_backend("astropy"):
                assert u.Unit("km / s") == u.km / u.s
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(copy_context().run, u.Unit, "km / s").result() == u.km / u.s
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert u.Unit("km / s") == u.km / u.s
            assert sum(calls.values()) == 1
            raise RuntimeError("unwind")
    assert Generic._do_parse == original
    with rt.accelerate_unit_parsing():
        assert Generic._do_parse == original


@pytest.mark.parametrize(
    "text,fmt", [("pixels", "fits"), ("kilomters", "generic"), ("m/s/kg", "generic")]
)
def test_warning_promoted_to_error_on_repeated_calls(text, fmt):
    def failure():
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(u.UnitsWarning) as raised:
                u.Unit(text, format=fmt, parse_strict="warn")
        error = raised.value
        return type(error), error.args, type(error.__cause__), type(error.__context__)

    expected = failure()
    with rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        assert failure() == failure() == expected
        if text != "m/s/kg":
            assert calls[("units.suggest", "rust", "same registry")] == 1


def test_disabled_name_changes_a_compound_unit_and_restores_it():
    original = observe("m / s", "generic")
    with u.set_enabled_units([u.m]):
        missing = observe("m / s", "generic")
    assert missing[0][0] is ValueError
    with rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        assert observe("m / s", "generic") == original
        with u.set_enabled_units([u.m]):
            assert observe("m / s", "generic") == missing
            # FITS has its own registry even when Generic cannot see the second.
            assert u.Unit("m / s", format="fits") == u.m / u.s
        assert observe("m / s", "generic") == original
        assert calls[("units.parse", "rust", "generic")] == 2
        assert calls[("units.parse", "rust", "fits")] == 1
        assert calls[("units.parse", "astropy", "reference")] == 1


def test_scope_releases_changed_bindings_without_overwriting_them(monkeypatch):
    inherited = Generic._do_parse
    with monkeypatch.context() as patch:
        # Install and remove the replacement ourselves because the inherited
        # descriptor must be visible again after the test.
        with rt.accelerate_unit_parsing():
            replacement = classmethod(inherited.__func__)
            Generic._do_parse = replacement
        try:
            assert vars(Generic)["_do_parse"] is replacement
            with rt.accelerate_unit_parsing():
                assert vars(Generic)["_do_parse"] is replacement
        finally:
            del Generic._do_parse
        patch.setattr(astropy, "__version__", "future")
        with rt.accelerate_unit_parsing():
            assert "_do_parse" not in vars(Generic)


def test_suggestion_cache_capacity_and_expiration():
    with rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        # A small registry makes filling the bounded cache cheap.
        with u.set_enabled_units([u.m]):
            for i in range(129):
                assert Generic._did_you_mean_units(f"unknown{i}") == ""
            assert Generic._did_you_mean_units("unknown0") == ""
            assert Generic._did_you_mean_units("unknown128") == ""
            assert calls[("units.suggest", "rust", "same registry")] == 1
            assert calls[("units.suggest", "rust", "character bound")] == 130
    with u.set_enabled_units([u.m]), rt.accelerate_unit_parsing(), rt.capture_dispatch() as calls:
        assert Generic._did_you_mean_units("unknown0") == ""
        assert calls[("units.suggest", "rust", "character bound")] == 1


@pytest.mark.parametrize("strict", ["warn", "silent", "raise"])
def test_fits_reader_preserves_units_masks_and_failure_order(tmp_path, strict):
    path = tmp_path / "photometry.fits"
    # The two nonstandard spellings also occur in the public Kepler files.
    names = ["SPEED", "FLUX", "FLUX_ERR", "X"]
    columns = [
        fits.Column(name=name, format="D", unit=unit, array=[0.0, -0.0, np.nan, 1.25])
        for name, unit in zip(names, ["km / s", "e-/s", "e-/s", "pixels"], strict=True)
    ]
    hdu = fits.BinTableHDU.from_columns(columns)
    hdu.header["OBJECT"] = "trial"
    hdu.writeto(path)
    before = path.read_bytes()

    def read():
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                table = Table.read(path, hdu=1, unit_parse_strict=strict)
            except ValueError as error:
                assert strict == "raise"
                result = type(error), str(error), type(error.__cause__)
            else:
                assert strict != "raise" and table.colnames == names
                assert table["SPEED"].unit == u.km / u.s
                assert all(type(table[k].unit) is u.UnrecognizedUnit for k in names[1:])
                result = (
                    type(table),
                    table.meta,
                    [
                        (
                            type(c),
                            c.dtype,
                            snapshot(c.unit),
                            np.asarray(c).tobytes(),
                            np.ma.getmaskarray(c).tobytes(),
                        )
                        for c in table.columns.values()
                    ],
                )
            assert len(seen) == (3 if strict == "warn" else 0)
            return result, [(w.category, str(w.message), w.filename, w.lineno) for w in seen]

    expected = read()
    with rt.capture_dispatch() as calls, rt.accelerate_unit_parsing():
        assert read() == read() == expected
        assert calls[("units.parse", "rust", "fits")] == 2
        assert calls[("units.suggest", "rust", "same registry")] >= 1
    assert path.read_bytes() == before
