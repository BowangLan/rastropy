"""Use Astropy's unmodified public calls as an independent clipping oracle."""

import warnings
from contextlib import nullcontext
from itertools import product

import numpy as np
import pytest
from astropy import stats as oracle
from astropy import units as u
from astropy.utils.exceptions import AstropyUserWarning
from rastropy_storage_test_helpers import backend_count, snapshot

import rastropy as r
from rastropy import stats as candidate

REDUCERS = list(product(("mean", "median"), ("std", "mad_std")))
TYPES = ("<f4", ">f4", "<f8", ">f8")
RATE = u.electron / u.s


def rate(n, dtype, seed=147, unit=RATE):
    values = np.random.default_rng(seed).normal(23, 3, n).astype(dtype)
    values[::43] += 62
    values[1::99] -= 55
    x = u.Quantity(values, unit, copy=False)
    x.info.name = "flux"
    x.info.description = "Background-subtracted flux"
    x.info.format = "{:14.7e}"
    x.info.meta = {"source": [2, 7], "instrument": "CCD"}
    return x


def _record(a):
    if not isinstance(a, np.ndarray):
        return type(a), np.asarray(a).dtype, np.asarray(a).tobytes()
    meta = None
    if isinstance(a, u.Quantity) and "info" in vars(a):
        meta = a.info.name, a.info.description, a.info.format, repr(a.info.meta)
    return (snapshot(a), id(getattr(a, "unit", None)), meta)


def observe(obj, x, masked, copy):
    output, lo, hi = obj(x, masked=masked, copy=copy, return_bounds=True)
    assert lo is obj._min_value and hi is obj._max_value
    assert lo.unit is x.unit and hi.unit is x.unit
    assert "info" not in vars(lo) and "info" not in vars(hi)
    storage = _record(output)
    if masked:
        storage += (
            snapshot(output._mask),
            output._sharedmask,
            output.hardmask,
            _record(output.fill_value),
            _record(output.data),
        )
    else:
        assert type(output) is u.Quantity and output.unit is x.unit
    state = (
        _record(lo),
        _record(hi),
        obj._niterations,
        _record(x),
        storage,
        np.shares_memory(x, output),
    )
    if output.size and output.flags.writeable:
        np.asarray(output).flat[0] = 122.125
    if masked:
        output.mask.flat[0] = ~output.mask.flat[0]
    if not masked and "info" in vars(output):
        output.info.name = "changed"
        output.info.meta["source"].append(9)
    before = (obj._min_value, obj._max_value, obj._niterations)
    _, left, right = obj(x[:0], return_bounds=True)
    assert left is before[0] and right is before[1] and obj._niterations == before[2]
    return state, _record(x), _record(output)


@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("masked,copy", list(product((True, False), repeat=2)))
@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("layout", ["flat", "stride", "read_only", "missing"])
def test_original_quantity_class_storage_units_and_reuse(
    dtype, layout, masked, copy, center, scale
):
    def run():
        x = rate(2071, dtype)
        if layout == "stride":
            x = x[::-2]
        elif layout == "missing":
            x.value[3::17] = np.nan
            x.value[4:6] = [-np.inf, np.inf]
        elif layout == "read_only":
            x.flags.writeable = False
        obj = oracle.SigmaClip(cenfunc=center, stdfunc=scale, sigma_lower=2.8, sigma_upper=2.5)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            first = observe(obj, x, masked, copy)
            second = observe(obj, rate(1601, dtype, unit=u.Jy), masked, copy)
        return first, second

    expected = run()
    with r.accelerate_sigma_clip() as owner:
        assert run() == expected
    assert (owner.accepted, owner.declined) == (2, 0)


@pytest.mark.parametrize("n", [8, 9, 127, 128, 129, 8191, 8192, 8193, 15973, 16384, 24577, 65537])
@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("dtype", ["<f4", ">f4"])
@pytest.mark.parametrize("kind", ["plain", "masked", "quantity"])
def test_direct_import_matches_compaction_and_summary_without_scope(n, center, scale, dtype, kind):
    x = rate(n, dtype, seed=n)
    if kind != "quantity":
        x = x.value
    if kind == "masked":
        mask = np.zeros(n, bool)
        if n > 100:
            mask[::41] = True
        x = np.ma.MaskedArray(x, mask=mask)
        x.data[mask] = np.nan
    opts = dict(
        cenfunc=center,
        stdfunc=scale,
        maxiters=1 if n < 10 else None,
        sigma_lower=2.3,
        sigma_upper=3.1,
    )
    expected = oracle.sigma_clip(x, masked=False, return_bounds=True, **opts)
    original = oracle.sigma_clipped_stats(x, std_ddof=1, **opts)
    method = oracle.SigmaClip._sigmaclip_noaxis
    with r.capture_dispatch() as routes:
        actual = candidate.sigma_clip(x, masked=False, return_bounds=True, **opts)
        summary = candidate.sigma_clipped_stats(x, std_ddof=1, **opts)
    assert method is oracle.SigmaClip._sigmaclip_noaxis
    for a, b in zip((*actual, *summary), (*expected, *original), strict=True):
        assert _record(a) == _record(b)
    assert backend_count(routes, "stats.sigma_clip", "rust") == 1
    assert backend_count(routes, "stats.sigma_clipped_stats", "rust") == 1


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("action", ["always", "error", "ignore", "category", "custom"])
def test_invalid_warning_semantics_and_preexisting_state(dtype, action, monkeypatch):
    x = rate(2048, dtype)
    x.value[7:10] = [np.inf, np.nan, -np.inf]

    def run():
        clip = oracle.SigmaClip()
        clip._niterations = 31
        clip._min_value, clip._max_value = np.float64(-87), np.float64(12)
        with warnings.catch_warnings(record=True) as seen:
            if action == "category":
                warnings.simplefilter("ignore", AstropyUserWarning)
            elif action == "custom":
                warnings.simplefilter("always")
            else:
                warnings.simplefilter(action)
            try:
                result = clip(x)
                observation = (_record(result.data), snapshot(result.mask))
            except AstropyUserWarning as exc:
                observation = (type(exc), str(exc))
            output = (
                observation,
                _record(clip._min_value),
                _record(clip._max_value),
                clip._niterations,
            )
            return output, [(w.category, str(w.message), w.filename, w.lineno) for w in seen]

    callbacks = []
    warn = warnings.warn
    if action == "custom":

        def capture(*args, **kwargs):
            callbacks.append(args)
            return warn(*args, **kwargs)

        monkeypatch.setattr(warnings, "warn", capture)
    expected = run()
    with r.accelerate_sigma_clip() as scope:
        assert run() == expected
    assert scope.accepted == int(action == "ignore")
    assert scope.declined == int(action != "ignore")
    if action == "error":
        assert expected[0][-1] == 31
    if action == "custom":
        assert len(callbacks) == 2


@pytest.mark.parametrize(
    "kind",
    [
        "float64_multiplier",
        "custom",
        "strict",
        "disabled",
        "angle",
        "under",
        "over",
        "metadata",
        "ties",
        "callback",
        "buffer",
    ],
)
def test_unsupported_inputs_call_original(kind):
    from astropy.coordinates import Angle

    x = rate(2048, ">f4")
    opts = {}
    ctx = nullcontext()
    if kind == "float64_multiplier":
        opts["sigma"] = np.float64(3.0)
    if kind == "custom":
        opts["stdfunc"] = np.nanstd
    if kind == "strict":
        ctx = np.errstate(over="raise")
    if kind == "disabled":
        ctx = r.use_backend("astropy")
    if kind == "angle":
        x = Angle(x.value, unit=u.deg)
    if kind == "under":
        x.value[3] = 1.0e-13
    if kind == "over":
        x.value[8] = 1.0e13
    if kind == "metadata":
        x.info.meta = {"key": complex(1, 2)}
    if kind == "ties":
        x.value[:] = np.resize([-1, 1], x.shape)
        opts["sigma"] = 1.0
    if kind == "callback":
        x.info.format = lambda a: str(a)
    if kind == "buffer":
        ctx = _small_buffer()
    with ctx:
        expected = oracle.sigma_clip(x, masked=False, return_bounds=True, **opts)
        with r.capture_dispatch() as routes, r.accelerate_sigma_clip() as scope:
            actual = candidate.sigma_clip(x, masked=False, return_bounds=True, **opts)
    for a, b in zip(actual, expected, strict=True):
        assert _record(a) == _record(b)
    assert not scope.accepted and scope.declined == 1
    assert backend_count(routes, "stats.sigma_clip", "astropy") == 1


def _small_buffer():
    from contextlib import contextmanager

    @contextmanager
    def changed():
        original = np.getbufsize()
        try:
            np.setbufsize(1024)
            yield
        finally:
            np.setbufsize(original)

    return changed()
