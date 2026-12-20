"""The published caller must preserve no-fit powers and all defined outputs."""

from copy import deepcopy

import numpy as np
import pytest
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import study
from docs.benchmarks.eclipse_selection.completion import bridge, prefix
from examples import keller_population as app

MISSING = [
    74892,
    89455,
    187669,
    245920,
    247952,
    257604,
    288084,
    288761,
    291640,
    298752,
    302139,
    310944,
    341255,
    342271,
    348198,
    392055,
    396458,
]


def observed():
    series, _ = study.inputs(19, "observed", *study.rows(19, False), False)
    model, periods, widths, _ = app.prepare(series.time, series.flux, "short")
    ids = np.ravel([(i, i + 1) for i in MISSING])
    return model, series.time, series.flux, periods[ids], widths


def test_no_fit_in_observed_light_curve():
    model, t, x, p, w = observed()
    before = methods.bls_impl
    inputs = (t, x, p, w)
    prior = [a.tobytes() for a in inputs]
    output = app.peak(model, t, p, w)
    with rt.accelerate_transit_search(workers=1) as scope:
        selected = app.peak(model, t, p, w)
    assert methods.bls_impl is before
    assert [scope.accepted, scope.declined, scope.last_workers, scope.restored] == [0, 1, 0, True]
    assert np.isneginf(output[0].power[::2]).all() and np.isfinite(output[0].power[1::2]).all()
    (reference, k, m), missing = bridge.defined(output, inputs)
    (candidate, j, n), ids = bridge.defined(selected, inputs)
    assert k == j and m.tobytes() == n.tobytes()
    assert missing == ids == list(range(0, len(p), 2)) and k not in missing
    for key in SCIENCE:
        a, b = reference[key], candidate[key]
        assert a.tobytes() == b.tobytes()
        if key not in ("period", "power"):
            assert a[1::2].tobytes() == output[0][key][1::2].tobytes()
            assert np.isneginf(a[::2]).all()
            assert not np.shares_memory(a, output[0][key])
    assert reference.power.tobytes() == output[0].power.tobytes()
    assert prior == [a.tobytes() for a in inputs]
    # Remove only the undefined trials for this control, never in the science run.
    with rt.accelerate_transit_search(workers=1) as control:
        good = app.peak(model, t, p[1::2].copy(), w)
    assert (
        control.accepted == control.last_workers == 1 and control.declined == 0 and control.restored
    )
    for key in SCIENCE:
        assert good[0][key].tobytes() == reference[key][1::2].tobytes()


def test_ignore_only_the_six_undefined_fields():
    model, t, x, p, w = observed()
    result = app.peak(model, t, p, w)
    a = result[0]
    for key in SCIENCE[2:]:
        a[key][::2] = -21.25
    (first, _, _), _ = bridge.defined(result, (t, x, p, w))
    for key in SCIENCE[2:]:
        assert (a[key][::2] == -21.25).all()
        a[key][::2] = 1000.0
    (second, _, _), _ = bridge.defined(result, (t, x, p, w))
    for key in SCIENCE[2:]:
        assert first[key].tobytes() == second[key].tobytes()
        a[key][1] = np.nextafter(a[key][1], np.inf)
    (third, _, _), _ = bridge.defined(result, (t, x, p, w))
    for key in SCIENCE[2:]:
        assert first[key].tobytes() != third[key].tobytes()
    a.power[0] = np.nan
    with pytest.raises(ValueError):
        bridge.defined(result, (t, x, p, w))


def test_preserve_finite_results_and_detect_aliasing():
    model, t, x, p, w = observed()
    p = p[1::2].copy()
    result = app.peak(model, t, p, w)
    checked, ids = bridge.defined(result, (t, x, p, w))
    assert checked is result and not ids
    result[0]["duration"] = result[0]["depth"]
    with pytest.raises(ValueError, match="alias"):
        bridge.defined(result, (t, x, p, w))


def test_supplement_never_claims_native_on_delegation():
    value = dict(no_fit=[74892])
    science = dict(bands={"short": value})
    sample = dict(
        pid=1,
        arm="rust",
        kib=128,
        outcome=digest(canonical(science)),
        clocks={"short": dict(route=bridge.DELEGATED, grid=[1, 1], search=[1, 1])},
    )
    bridge.check_visit(sample, "rust", science)
    with pytest.raises(ValueError, match="dispatch"):
        study.check_visit(sample, "rust", science)
    for route in (bridge.NATIVE, [0, 1, 0, False], [0, 0, 0, True]):
        other = deepcopy(sample)
        other["clocks"]["short"]["route"] = route
        with pytest.raises(ValueError, match="dispatch"):
            bridge.check_visit(other, "rust", science)
    value["no_fit"] = []
    sample["outcome"] = digest(canonical(science))
    with pytest.raises(ValueError, match="dispatch"):
        bridge.check_visit(sample, "rust", science)


def test_recheck_missing_frequencies_by_refitting():
    series, _ = study.inputs(19, "observed", *study.rows(19, False), False)
    n = len(grid("short", np.ptp(series.time))[0])
    band = dict(no_fit=MISSING, ties=[dict(index=6)], sizes=[len(series.time), n])
    bridge.check_band(series, "short", band, True)
    for ids in ([74893], [74892, 74892], [74892, 6], [6], [n], [-1], [False]):
        with pytest.raises(ValueError):
            bridge.check_band(series, "short", dict(band, no_fit=ids), True)


@pytest.mark.parametrize("index", [0, 18, 19, 26, 63])
def test_restart_keeps_scenario_order(index):
    all_rows = [s for s in study.schedule(index // 4) if s[0] == index]
    for n in range(6):
        assert bridge.schedule(index, n) == all_rows[n:]
    with pytest.raises(ValueError):
        bridge.schedule(index, 6)


def test_keep_every_matched_pair_and_no_lone_clock():
    doc, remaining = prefix.read(4)
    assert len(doc["pairs"]) == 18 and not remaining
    assert doc["complete"] is False
    plan = study.schedule(4)
    assert plan[18:] == bridge.schedule(19, 0)
    raw = (bridge.HERE / "cohort04.jsonl").read_bytes()
    one = b"".join(raw.splitlines(keepends=True)[:2])
    first, pending = prefix.verify(one, 4, [])
    assert not first["pairs"] and len(pending) == 1
    with pytest.raises(ValueError):
        prefix.verify(raw, 4, [])
    with pytest.raises(ValueError, match="digest"):
        prefix.verify(raw, 4, ["0" * 64] * 18)
