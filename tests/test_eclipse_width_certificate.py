"""Exercise the subset proof independently of the original stellar periodograms."""

import itertools

import numpy as np
import pytest

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.half_orbit import calls, search, study
from examples import short_eclipse_search as example


def test_all_ten_thousand_four_period_power_configurations():
    """Every monotone score pair on {-inf, 0, 1, 2}, independently at four trials."""
    possible = (-np.inf, 0, 1, 2)
    states = [(x, y) for x in possible for y in possible if y <= x]
    assert len(states) ** 4 == 10000
    p = np.ones(4)
    for row in itertools.product(states, repeat=4):
        old, limited = np.asarray(row, dtype=float).T
        duration = np.where(old == limited, 0.5, np.nextafter(0.5, 1.0))
        allowed, risk, counts = search.bound(old, p, duration)
        assert not np.any(allowed & risk)
        exact = np.where(allowed, old, np.where(risk, limited, -np.inf))
        assert counts["refit"] == int(risk.sum())
        result = search.winner(exact)
        if np.max(limited) == -np.inf:
            assert result is None
        else:
            first = int(np.argmax(limited))
            tied = limited == limited[first]
            assert result["power"] == limited[first]
            assert result["index"] == first
            assert result["maxima"] == np.count_nonzero(tied)
            assert result["positions"] == digest(np.packbits(tied, bitorder="little"))


def sample():
    rng = np.random.default_rng(2387)
    time = np.r_[0, np.sort(rng.uniform(0, 650, 128)), 650]
    error = rng.uniform(0.02, 0.14, len(time))
    return time, rng.normal(size=len(time)), error


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("score", example.OBJECTIVES)
@pytest.mark.parametrize("weighted", [False, True])
def test_subset_and_complete_are_identical_to_grouped_search(band, score, weighted):
    data = sample()
    p, w, _ = grid(band, 0.045)
    t, x, err = data
    fitter = calls.Fitter(t, x, err if weighted else None, score)
    baseline = example.peak(fitter.model, t, p, w, score)
    checked = search.run(data, p, w, score, weighted, rt)
    partial = search.run(data, p, w, score, weighted, rt, complete=False)
    assert checked["solution"] == checked["ties"][0] == partial["solution"]
    assert baseline == checked["solution"]["candidate"]
    assert checked["winner"] == partial["winner"]
    assert [z["candidate"]["index"] for z in checked["ties"]] == sorted(
        {z["candidate"]["index"] for z in checked["ties"]}
    )
    for row in partial["regions"]:
        assert "full" not in row
    for row in checked["regions"]:
        assert ("full" in row) == (row["widths"] < len(w))
        assert ("subset" in row) == (row["trial_count"] > 0)
        if "full" in row:
            assert row["full"]["route"][0] == "rust"
    assert checked["proof"]["removed"] > 0


def test_equal_scores_after_removing_long_boxes_keep_period_order():
    t = np.linspace(0, 2.5, 97)
    data = (t, np.zeros_like(t), np.ones_like(t))
    p, w, _ = grid("short", 0.02)
    answer = search.run(data, p, w, "likelihood", False, rt)
    assert answer["winner"]["maxima"] == len(p)
    assert answer["winner"]["index"] == 0 and answer["proof"]["refit"] == 0
    assert [row["candidate"]["index"] for row in answer["ties"]] == list(range(len(p)))


def test_no_fit_fields_have_no_scientific_content():
    model = calls.Fitter(np.zeros(32), np.arange(32.0), None, "snr")
    p = np.ones(8)
    w = np.array([0.125])
    fit, record = model.pair(p, w, rt)
    assert record["no_fit"] == list(range(8))
    assert record["route"][0] == "astropy"
    for key in calls.SCIENCE[1:]:
        assert np.isneginf(fit[key]).all()
    with pytest.raises(ValueError, match="finite winner"):
        model.solution(fit, 0)


@pytest.mark.parametrize(
    "field", ["widths", "state", "input_sha256", "sha256", "no_fit", "candidate"]
)
def test_archived_inequality_cannot_substitute_for_original_bytes(field):
    t, x, err = sample()
    p, w, _ = grid("short", 0.015)
    f = calls.Fitter(t, x, err, "likelihood")
    _, doc = search.original(f, p, w, rt, None)
    record = dict(
        objective="likelihood",
        sizes=[len(t), len(p), len(w)],
        widths=w.tolist(),
        oversample=10,
        state=digest(canonical(f.state(p, w)[0][0])),
        input_sha256=digest(np.stack([t, x])),
        sha256=dict(doc["hashes"], mask=doc["mask"]),
        no_fit=doc["no_fit"],
        candidate=doc["candidate"],
    )
    assert search.original(f, p, w, rt, record)[1] == doc
    record[field] = None
    with pytest.raises(ValueError):
        search.original(f, p, w, rt, record)


@pytest.mark.parametrize("field", ["period", "order", "objective", "nan", "alias", "layout"])
def test_reject_unsupported_output_state(field):
    t, x, err = sample()
    p, w, _ = grid("long", 0.01)
    f = calls.Fitter(t, x, err, "snr")
    r, _ = f.call(p, w)
    if field == "period":
        r.period[0] += 0.001
    elif field == "order":
        r["power"] = r.pop("power")
    elif field == "objective":
        r["objective"] = "likelihood"
    elif field == "nan":
        r.power[2] = np.nan
    elif field == "alias":
        r["depth"] = r["power"]
    elif field == "layout":
        r["depth"] = r.depth[::-1]
    with pytest.raises(ValueError):
        calls.inspect(r, (t, x, p, w, err), "snr")


def test_all_cases_count_even_if_unsearchable():
    for group, n in [("known", 132), ("field", 768)]:
        plan = [tuple(x) for j in range(study.PARTS[group]) for x in study.sequence(group, j)]
        assert len(set(plan)) == len(plan) == n
    for bad in (-1, 8, True, 0.5):
        with pytest.raises(ValueError):
            study.sequence("field", bad)


def test_exactly_half_is_eligible_for_reuse_and_an_illegal_peak_must_be_refitted():
    fit = dict(duration=0.5, days=1.0)
    old = {"bands": {"long": {"candidate": fit}}}
    assert study.policy("known", "long", old) == "complete"
    assert study.policy("field", "long", old) == "unchanged"
    fit["duration"] = np.nextafter(0.5, 1)
    assert study.policy("field", "long", old) == "subset"
    assert study.policy("field", "short", {"bands": {}}) == "ineligible"
