"""Focused bridge obligations; run only after Root builds/adopts the staged source."""

import cProfile
import re
import struct
import sys
import threading
import warnings
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, Latitude, Longitude, SkyCoord
from astropy.table import Column

import rastropy._angle_scope as p
from rastropy import use_backend

NATIVE = pytest.mark.skipif(not p._runtime_supported(), reason="qualified native parser required")


def text(n=256, value="01 02 03.400000"):
    return np.array([value] * n)


def capture(function, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = function(*args, **kwargs)
            error = None
        except Exception as failure:
            value, error = None, (type(failure), str(failure))
    return value, error, [(type(item.message), str(item.message)) for item in caught]


def same(actual, expected):
    assert type(actual) is type(expected)
    assert actual.unit is expected.unit
    assert actual.dtype is expected.dtype and actual.shape == expected.shape
    assert actual.strides == expected.strides and actual.flags == expected.flags
    assert actual.value.tobytes() == expected.value.tobytes()
    assert type(actual.base) is type(expected.base)
    assert not np.shares_memory(actual, expected)
    if type(actual) is Longitude:
        assert actual.wrap_angle.unit is expected.wrap_angle.unit
        assert actual.wrap_angle.value.tobytes() == expected.wrap_angle.value.tobytes()


def parser_state():
    state = vars(p._THREAD_LOCAL)
    if "_parser" not in state:
        return {"initialized": False}
    parser, lexer = state["_parser"].parser, state["_lexer"]
    symbols = []
    for symbol in parser.symstack:
        value = getattr(symbol, "value", None)
        if isinstance(value, tuple):
            value = tuple(struct.pack("=d", x).hex() if type(x) is float else x for x in value)
        symbols.append((symbol.type, value))
    return {
        "initialized": True,
        "lexdata": lexer.lexdata,
        "lexpos": lexer.lexpos,
        "lexlen": lexer.lexlen,
        "lineno": lexer.lineno,
        "lexstate": lexer.lexstate,
        "lexstatestack": tuple(lexer.lexstatestack),
        "statestack": tuple(parser.statestack),
        "symstack": symbols,
    }


def test_native_symbol_cannot_be_silently_replaced_with_all_skips():
    assert p._PARSE_OK and p._SOURCE_OK and p._NUMERIC_HELPERS_OK
    assert p._runtime_supported() is (sys.version_info[:2] == (3, 12))
    assert p._PARSE.__self__ is p._NATIVE


@NATIVE
@pytest.mark.parametrize(
    "cls,unit",
    [
        (Angle, u.deg),
        (Angle, u.hourangle),
        (Angle, u.hour),
        (Longitude, u.deg),
        (Longitude, u.hourangle),
        (Longitude, u.hour),
        (Latitude, u.deg),
    ],
)
@pytest.mark.parametrize("copy", [True, None])
@pytest.mark.parametrize("cold", [False, True])
def test_bits_classes_layout_cache_counts_and_selected_parser_state(cls, unit, copy, cold):
    data = text()
    data[-1] = "02 03 04.500000"
    before = data.tobytes(), data.flags.writeable
    normalizer = p._NORMALIZER
    previous_parser = vars(p._THREAD_LOCAL).copy()
    try:
        normalizer.cache_clear()
        if cold:
            vars(p._THREAD_LOCAL).clear()
        reference = cls(data, unit=unit, copy=copy)
        expected_cache = normalizer.cache_info()
        expected_parser = parser_state()
        normalizer.cache_clear()
        if cold:
            vars(p._THREAD_LOCAL).clear()
        scope = p.accelerate_angle_parsing()
        with scope:
            actual = cls(data, unit=unit, copy=copy)
            actual_cache, actual_parser = normalizer.cache_info(), parser_state()
        same(actual, reference)
        assert actual_cache == expected_cache
        assert actual_cache.hits + actual_cache.misses == 3 * data.size + 4
        assert actual_parser == expected_parser
        assert scope.counts["accepted"] == 1
        assert scope.counts["cache_replayed_calls"] == 3 * data.size - 5
        assert scope.restored and vars(Angle)["__new__"] is p._NEW_DESCRIPTOR
        assert before == (data.tobytes(), data.flags.writeable)
    finally:
        vars(p._THREAD_LOCAL).clear()
        vars(p._THREAD_LOCAL).update(previous_parser)


@NATIVE
@pytest.mark.parametrize("cls,unit", [(Angle, u.deg), (Latitude, u.deg), (Longitude, u.hourangle)])
def test_negative_zero_bits_survive_native_component_assembly(cls, unit):
    data = text(value="-00:00:00.000000")
    reference = cls(data, unit=unit)
    with p.accelerate_angle_parsing() as scope:
        actual = cls(data, unit=unit)
    same(actual, reference)
    assert scope.counts["accepted"] == 1
    assert np.signbit(actual.value).all()


@NATIVE
@pytest.mark.parametrize("wrap", [180 * u.deg, 90 * u.deg, 360 * u.deg])
def test_positive_longitude_custom_outer_wrap_retains_original_cache_transition(wrap):
    data = text(value="23:59:59.999999")
    p._NORMALIZER.cache_clear()
    reference = Longitude(data, unit=u.hourangle, wrap_angle=wrap)
    expected_cache = p._NORMALIZER.cache_info()
    p._NORMALIZER.cache_clear()
    with p.accelerate_angle_parsing() as scope:
        actual = Longitude(data, unit=u.hourangle, wrap_angle=wrap)
        actual_cache = p._NORMALIZER.cache_info()
    same(actual, reference)
    assert actual_cache == expected_cache and scope.counts["accepted"] == 1


@NATIVE
@pytest.mark.parametrize("column_kind", ["contiguous", "strided", "readonly"])
def test_original_column_bytes_decode_route_is_accelerated_and_plain_bytes_are_literal(column_kind):
    col = Column([b"01 02 03.4"] * (512 if column_kind == "strided" else 256), dtype="S10")
    if column_kind == "strided":
        col = col[::2]
    if column_kind == "readonly":
        col.flags.writeable = False
    assert type(col) is Column and type(col[0]) is str
    before = col.tobytes(), col.dtype.str, col.strides, col.flags.writeable
    reference = Angle(col, unit=u.hourangle)
    with p.accelerate_angle_parsing() as scope:
        actual = Angle(col, unit=u.hourangle)
    same(actual, reference)
    assert scope.snapshot()["counts"]["column_accepts"] == 1
    assert before == (col.tobytes(), col.dtype.str, col.strides, col.flags.writeable)
    plain = np.asarray(col)
    expected = capture(Angle, plain, unit=u.hourangle)
    with p.accelerate_angle_parsing() as scope:
        observed = capture(Angle, plain, unit=u.hourangle)
    assert expected[1:] == observed[1:]
    if expected[0] is not None:
        same(observed[0], expected[0])
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == 0


@NATIVE
@pytest.mark.parametrize("index", [0, 127, 255])
@pytest.mark.parametrize("bad", ["nonsense", "24:00:00", "01:60:00", "01:01:60", "-00:99:01"])
def test_invalid_or_warning_row_uses_entire_original_call_before_any_extra_parse(index, bad):
    data = text().astype("U24")
    data[index] = bad
    p._NORMALIZER.cache_clear()
    expected = capture(Angle, data, unit=u.hourangle)
    expected_cache = p._NORMALIZER.cache_info()
    p._NORMALIZER.cache_clear()
    with p.accelerate_angle_parsing() as scope:
        actual = capture(Angle, data, unit=u.hourangle)
        actual_cache = p._NORMALIZER.cache_info()
    assert actual[1:] == expected[1:] and actual_cache == expected_cache
    if expected[0] is not None:
        same(actual[0], expected[0])
    assert scope.counts["accepted"] == 0


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "negative_long_custom_wrap",
        "latitude_invalid_middle",
        "float32",
        "copy_false",
        "plain_bytes",
        "object",
        "two_dim",
        "small",
        "strided_unicode",
        "unaligned_unicode",
    ],
)
def test_declared_unadmitted_semantics_are_literal_original_results_or_failures(case):
    cls, data, kwargs = Angle, text(), {"unit": u.deg}
    if case == "negative_long_custom_wrap":
        cls, data, kwargs = (
            Longitude,
            text(value="-01:00:00.000001"),
            {"unit": u.deg, "wrap_angle": 180 * u.deg},
        )
    elif case == "latitude_invalid_middle":
        cls = Latitude
        data[127] = "90:00:00.000001"
        kwargs["dtype"] = np.float32
    elif case == "float32":
        kwargs["dtype"] = np.float32
    elif case == "copy_false":
        kwargs["copy"] = False
    elif case == "plain_bytes":
        data = data.astype("S24")
    elif case == "object":
        data = data.astype(object)
    elif case == "two_dim":
        data = data.reshape(16, 16)
    elif case == "small":
        data = data[:3]
    elif case == "strided_unicode":
        data = text(512)[::2]
    elif case == "unaligned_unicode":
        data = np.ndarray((256,), dtype="U16", buffer=bytearray(256 * 64 + 1), offset=1)
        data[:] = "01 02 03.4"
    expected = capture(cls, data, **kwargs)
    with p.accelerate_angle_parsing() as scope:
        actual = capture(cls, data, **kwargs)
    assert actual[1:] == expected[1:]
    if expected[0] is not None:
        same(actual[0], expected[0])
    assert scope.counts["accepted"] == 0


@NATIVE
def test_original_skycoord_class_and_internal_angle_bindings_reach_native_column_route():
    ra = Column([b"01 02 03.4"] * 256, dtype="S10")
    dec = Column([b"-04 05 06"] * 256, dtype="S9")
    reference = SkyCoord(ra, dec, unit=(u.hourangle, u.deg))
    with p.accelerate_angle_parsing() as scope:
        actual = SkyCoord(ra, dec, unit=(u.hourangle, u.deg))
    assert type(actual) is type(reference) is SkyCoord
    same(actual.ra, reference.ra)
    same(actual.dec, reference.dec)
    assert scope.counts["accepted"] == scope.counts["column_accepts"] == 2


@NATIVE
def test_backend_disable_profile_and_native_alias_replacement_delegate(monkeypatch):
    data = text()
    original = Angle(data, unit=u.deg)
    for mode in ["backend", "environment", "profile", "native_alias"]:
        scope = p.accelerate_angle_parsing()
        called = []
        with monkeypatch.context() as patch:
            if mode == "environment":
                patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            if mode == "native_alias":
                patch.setattr(p, "_PARSE", lambda *a, **kw: called.append(True))
            profiler = cProfile.Profile()
            if mode == "profile":
                profiler.enable()
            try:
                if mode == "backend":
                    with use_backend("astropy"), scope:
                        actual = Angle(data, unit=u.deg)
                else:
                    with scope:
                        actual = Angle(data, unit=u.deg)
            finally:
                if mode == "profile":
                    profiler.disable()
        same(actual, original)
        assert not called and scope.counts["accepted"] == 0


@NATIVE
def test_normalizer_alias_replacement_does_not_execute_replacement(monkeypatch):
    called = []
    with p.accelerate_angle_parsing() as scope:
        with monkeypatch.context() as patch:
            patch.setattr(p, "_NORMALIZER", lambda *a, **kw: called.append(True))
            actual = Angle(text(), unit=u.deg)
    assert type(actual) is Angle and not called and scope.counts["accepted"] == 0


@NATIVE
def test_main_thread_context_drift_reentry_and_exception_restoration():
    scope = p.accelerate_angle_parsing()
    with pytest.raises(ValueError, match="sentinel"):
        with scope:
            with pytest.raises(p.ScopeError):
                p.accelerate_angle_parsing().__enter__()
            with pytest.raises(p.ScopeError):
                copy_context().run(scope.__exit__, None, None, None)
            raise ValueError("sentinel")
    assert scope.restored and not scope.active and vars(Angle)["__new__"] is p._NEW_DESCRIPTOR
    with pytest.raises(p.ScopeError):
        scope.__enter__()
    errors = []

    def foreign_entry():
        try:
            p.accelerate_angle_parsing().__enter__()
        except p.ScopeError as error:
            errors.append(str(error))

    thread = threading.Thread(target=foreign_entry)
    thread.start()
    thread.join()
    assert errors
    scope = p.accelerate_angle_parsing()
    with pytest.raises(p.ScopeError, match="drift"):
        with scope:
            Angle.__new__ = p._NEW_DESCRIPTOR
    assert scope.restored and vars(Angle)["__new__"] is p._NEW_DESCRIPTOR


@NATIVE
def test_entry_context_failure_rolls_back_without_changing_original_descriptor(monkeypatch):
    class BrokenContext:
        def set(self, value):
            raise RuntimeError("injected context-entry failure")

    scope = p.accelerate_angle_parsing()
    with monkeypatch.context() as patch:
        patch.setattr(p, "_CONTEXT", BrokenContext())
        with pytest.raises(RuntimeError, match="injected context-entry failure"):
            scope.__enter__()
    assert not scope.active and not scope.entered and not scope.installed
    assert scope.owner is scope.token is None and p._ACTIVE is None
    assert vars(Angle)["__new__"] is p._NEW_DESCRIPTOR


@NATIVE
def test_live_scalar_parser_and_normalizer_descriptor_rebinding_declines_native(monkeypatch):
    reference = Angle(text(), unit=u.deg)
    with p.accelerate_angle_parsing() as scope:
        with monkeypatch.context() as patch:
            patch.setattr(p._formats._AngleParser, "parse", p._formats._AngleParser.parse)
            original = p._ANGLE.__dict__["_convert_unit_to_angle_unit"]
            patch.setattr(p._ANGLE, "_convert_unit_to_angle_unit", staticmethod(p._NORMALIZER))
            assert p._ANGLE.__dict__["_convert_unit_to_angle_unit"] is not original
            actual = Angle(text(), unit=u.deg)
    same(actual, reference)
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == 0


@NATIVE
@pytest.mark.parametrize(
    "target", ["parser_wrapper", "parser_inner", "lexer_token", "token_UINT", "production"]
)
def test_live_parser_callback_drift_delegates_all_rows_and_cache_accesses(monkeypatch, target):
    # The public normalizer stays genuine. Only a live PLY callable is changed.
    Angle("01:02:03", unit=u.deg)
    wrapper = vars(p._THREAD_LOCAL)["_parser"]
    parser, lexer = vars(wrapper)["parser"], vars(p._THREAD_LOCAL)["_lexer"]
    assert p._live_parser_default()
    normalizer = p._NORMALIZER
    calls = []
    restorations = []
    old_token_present = "token" in vars(parser)
    old_token = vars(parser).get("token")
    if target == "parser_wrapper":
        owner, name = wrapper, "parse"
    elif target == "parser_inner":
        owner, name = parser, "parse"
    elif target == "lexer_token":
        owner, name = lexer, "token"
    elif target == "production":
        owner = next(
            value
            for value in vars(parser)["productions"]
            if vars(value).get("func") == "p_generic" and vars(value).get("len") == 5
        )
        name = "callable"
    else:
        owner = next(
            indexes
            for _, indexes in vars(lexer)["lexre"]
            if any(item is not None and item[1] == "UINT" for item in indexes)
        )
        name = next(
            index for index, item in enumerate(owner) if item is not None and item[1] == "UINT"
        )
    genuine = owner[name][0] if target == "token_UINT" else getattr(owner, name)

    def callback(*args, **kwargs):
        calls.append(1)
        return genuine(*args, **kwargs)

    data = text(value="01:02:03")
    # Install before drift so this checks the per-call guard, not just entry.
    scope = p.accelerate_angle_parsing()
    try:
        with scope:
            if target == "token_UINT":
                original_item = owner[name]
                owner[name] = (callback, original_item[1])
                restorations.append((owner, name, original_item))
            else:
                monkeypatch.setattr(owner, name, callback)
            assert p._NORMALIZER is normalizer
            assert not p._live_parser_default()
            normalizer.cache_clear()
            reference = p._EXPECTED_ORIGINAL(Angle, data, unit=u.deg)
            expected_cache = normalizer.cache_info()
            expected_calls = len(calls)
            calls.clear()
            normalizer.cache_clear()
            actual = Angle(data, unit=u.deg)
            actual_cache = normalizer.cache_info()
        same(actual, reference)
        assert actual_cache == expected_cache
        assert len(calls) == expected_calls and expected_calls >= data.size
        if target in ("parser_wrapper", "parser_inner", "production"):
            assert len(calls) == data.size
        assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
        assert scope.fallbacks["global_policy_or_binding"] > 0
    finally:
        for owner, index, item in restorations:
            owner[index] = item
        monkeypatch.undo()
        if old_token_present:
            vars(parser)["token"] = old_token
        else:
            vars(parser).pop("token", None)
    assert p._live_parser_default()


@NATIVE
def test_live_guard_preserves_cold_parser_initialization():
    saved = vars(p._THREAD_LOCAL).copy()
    try:
        vars(p._THREAD_LOCAL).clear()
        assert p._live_parser_default()
        assert vars(p._THREAD_LOCAL) == {}
        with p.accelerate_angle_parsing() as scope:
            assert scope.installed and vars(p._THREAD_LOCAL) == {}
        assert vars(p._THREAD_LOCAL) == {}
    finally:
        vars(p._THREAD_LOCAL).update(saved)


@NATIVE
def test_live_regex_drift_on_only_interior_row_delegates_before_native(monkeypatch):
    Angle("1:2:3", unit=u.deg)
    lexer = vars(p._THREAD_LOCAL)["_lexer"]
    rules = vars(lexer)["lexre"]
    regex, indexes = rules[0]
    changed = re.compile("(?!4)(?:" + regex.pattern + ")", regex.flags)
    data = text(value="1:2:3")
    data[127] = "4:5:6"
    assert p._live_parser_default()
    normalizer = p._NORMALIZER
    scope = p.accelerate_angle_parsing()
    try:
        with scope:
            rules[0] = (changed, indexes)
            assert p._NORMALIZER is normalizer
            assert not p._live_parser_default()
            normalizer.cache_clear()
            reference = capture(p._EXPECTED_ORIGINAL, Angle, data, unit=u.deg)
            expected_cache = normalizer.cache_info()
            assert reference[1] is not None, (
                "interior regex mutation must affect the genuine parser"
            )
            normalizer.cache_clear()
            actual = capture(Angle, data, unit=u.deg)
            actual_cache = normalizer.cache_info()
        assert actual[1:] == reference[1:]
        assert actual_cache == expected_cache
        assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
        assert scope.fallbacks["global_policy_or_binding"] > 0
    finally:
        rules[0] = (regex, indexes)
    assert p._live_parser_default()


@NATIVE
@pytest.mark.parametrize("target", ["regex_flags", "index_token", "ignore"])
def test_live_lexer_primitive_drift_uses_literal_original(monkeypatch, target):
    Angle("1:2:3", unit=u.deg)
    lexer = vars(p._THREAD_LOCAL)["_lexer"]
    rules = vars(lexer)["lexre"]
    regex, indexes = rules[0]
    saved_rule, saved_indexes = rules[0], indexes[:]
    data = text(value="1:2:3")
    data[127] = "4:5:6"
    scope = p.accelerate_angle_parsing()
    try:
        with scope:
            if target == "regex_flags":
                flags = (regex.flags & ~re.UNICODE) | re.ASCII
                rules[0] = (re.compile(regex.pattern, flags), indexes)
            elif target == "ignore":
                monkeypatch.setattr(lexer, "lexignore", " 4")
            else:
                index = next(i for i, item in enumerate(indexes) if item == (None, "COLON"))
                indexes[index] = (None, "DEGREE")
            assert not p._live_parser_default()
            p._NORMALIZER.cache_clear()
            reference = capture(p._EXPECTED_ORIGINAL, Angle, data, unit=u.deg)
            expected_cache = p._NORMALIZER.cache_info()
            p._NORMALIZER.cache_clear()
            actual = capture(Angle, data, unit=u.deg)
            actual_cache = p._NORMALIZER.cache_info()
        assert actual[1:] == reference[1:] and actual_cache == expected_cache
        if reference[0] is not None:
            same(actual[0], reference[0])
        assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
    finally:
        rules[0] = saved_rule
        indexes[:] = saved_indexes
        monkeypatch.undo()
    assert p._live_parser_default()


@NATIVE
@pytest.mark.parametrize("target", ["action", "goto", "defaulted_states", "production_length"])
def test_live_parser_structural_table_drift_is_declined_without_executing_bad_grammar(
    monkeypatch, target
):
    Angle("1:2:3", unit=u.deg)
    parser = vars(vars(p._THREAD_LOCAL)["_parser"])["parser"]
    assert p._live_parser_default()
    with monkeypatch.context() as patch:
        if target == "production_length":
            production = vars(parser)["productions"][17]
            patch.setattr(production, "len", vars(production)["len"] + 1)
        elif target == "defaulted_states":
            patch.setattr(parser, target, {})
        else:
            original = vars(parser)[target]
            changed = {state: row.copy() for state, row in original.items()}
            state = next(iter(changed))
            name = next(iter(changed[state]))
            changed[state][name] += 1
            patch.setattr(parser, target, changed)
        # Malformed LR tables may not terminate, so this regression checks the
        # admission predicate without invoking any deliberately broken parser.
        assert not p._live_parser_default()
    assert p._live_parser_default()


def _numeric_image(control=0x037F, mxcsr=0x1F80, status=0, errno=0):
    # Test-only decoder inputs are never passed to a state-restoration API.
    raw = bytearray(46)
    raw[:10] = b"PNM-FENV1\0"
    struct.pack_into("<H", raw, 10, control)
    struct.pack_into("<H", raw, 12, status)
    struct.pack_into("<I", raw, 38, mxcsr)
    struct.pack_into("<i", raw, 42, errno)
    return bytes(raw)


@pytest.mark.parametrize(
    "control,mxcsr,expected",
    [
        (0x037F, 0x1F80, True),
        (0x037F, 0x1FBF, True),
        (0x077F, 0x1F80, False),
        (0x0B7F, 0x1F80, False),
        (0x0F7F, 0x1F80, False),
        (0x027F, 0x1F80, False),
        (0x037E, 0x1F80, False),
        (0x035F, 0x1F80, False),
        (0x037F, 0x3F80, False),
        (0x037F, 0x5F80, False),
        (0x037F, 0x7F80, False),
        (0x037F, 0x1FC0, False),
        (0x037F, 0x9F80, False),
        (0x037F, 0x1F00, False),
        (0x037F, 0x0F80, False),
    ],
)
def test_numeric_decoder_nearest_masks_precision_ftz_daz_and_sticky_flags(control, mxcsr, expected):
    assert p._numeric_image_default(_numeric_image(control, mxcsr)) is expected


def test_numeric_decoder_requires_exact_format_but_ignores_unclaimed_flags_errno_metadata():
    image = bytearray(_numeric_image(status=0x3D, errno=-123))
    image[22:36] = bytes(range(1, 15))
    assert p._numeric_image_default(bytes(image))
    for invalid in (None, image, bytes(46), bytes(image[:-1]), bytes(image) + b"x"):
        assert not p._numeric_image_default(invalid)


@NATIVE
@pytest.mark.parametrize("target", ["native_binding", "module_family"])
def test_numeric_helper_replacement_declines_without_calling_replacement(monkeypatch, target):
    data = text()
    reference = Angle(data, unit=u.deg)
    called = []

    def replacement(*args):
        called.append(args)
        raise AssertionError("untrusted state helper executed")

    with monkeypatch.context() as patch:
        if target == "native_binding":
            patch.setattr(p._NATIVE, "_pnm_capture_state", replacement)
        else:
            changed = tuple(
                (name, replacement if name == "_pnm_capture_state" else function)
                for name, function in p._NUMERIC_HELPERS
            )
            patch.setattr(p, "_NUMERIC_HELPERS", changed)
        assert not p._numeric_policy()
        with p.accelerate_angle_parsing() as scope:
            actual = Angle(data, unit=u.deg)
    same(actual, reference)
    assert not called and not scope.installed
    assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0


@NATIVE
@pytest.mark.parametrize("mode", ["ignore", "raise", "call"])
def test_nondefault_numpy_error_policy_retains_literal_original(mode):
    data = text()
    reference = Angle(data, unit=u.deg)
    called = []
    before = np.geterrcall()
    try:
        if mode == "call":
            np.seterrcall(lambda *args: called.append(args))
        with np.errstate(invalid=mode):
            with p.accelerate_angle_parsing() as scope:
                actual = Angle(data, unit=u.deg)
        same(actual, reference)
        assert not called and not scope.installed
        assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
    finally:
        np.seterrcall(before)


@NATIVE
def test_replaced_numeric_decoder_is_never_invoked(monkeypatch):
    called = []

    def replaced(image):
        called.append(image)
        return True

    monkeypatch.setattr(p, "_numeric_image_default", replaced)
    with p.accelerate_angle_parsing() as scope:
        installed = scope.installed
    assert not installed and called == []
