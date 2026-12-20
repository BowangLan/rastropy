"""Keep the completeness denominator, pairing, science and scope decisions independent."""

from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.eclipse_selection import analysis as a
from docs.benchmarks.eclipse_selection import signals, study, verify
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.eclipse_selection.sample import HERE


def fixture_rows():
    """An artificial balanced panel with a single eligibility loss and some failed gates."""
    rows = []
    for i in range(64):
        for case in signals.CASES:
            eligible = case != "limit4" or i != 3
            passes = eligible and i % 4 == 0
            direct = i % 2 == 1 and case in signals.DEPTH and eligible
            post = i < 48 and eligible
            hit = post and (direct or case not in signals.DEPTH)
            band, seconds = signals.GROUPS[i // 16]
            row = dict(
                index=i,
                source=str(2**60 + i),
                case=case,
                eligible=eligible,
                passes=passes,
                hit=hit,
                confirmed=hit and i < 8,
                gates=3 if passes else (0 if eligible else -1),
                periods=10 if eligible else 0,
                affected=i,
                partial=0,
                delegated=int(i == 1),
                no_fit=int(i == 1),
                lost=int(not eligible),
                lost_later=0,
                band=band,
                seconds=seconds,
                injected_days=0.007,
                injected_center=0.001,
                post=post,
                direct=direct,
                maxima=1,
                closest_steps=0 if direct else 2,
                half_steps=8,
                double_steps=7,
                rejected="" if post else "duration",
            )
            for j, arm in enumerate(study.ARMS):
                row[arm + "_kib"] = 50 * i + 1
                for k, clock in enumerate(a.CLOCKS):
                    row[f"{arm}_{clock}_ns"] = (i + 2) * (j + k + 1) if eligible else None
            rows.append(row)
    return rows


def test_no_implicit_tie_harmonic_or_later_rescue():
    peak = dict(direct=False, post=True, closest_tied_steps=0.01, half_period_steps=0.1)
    validation = dict(supported=True)
    assert a.evaluate(peak, validation) == (False, False)
    assert a.evaluate(dict(peak, direct=True, post=False), validation) == (False, False)
    assert a.evaluate(dict(peak, direct=True), {}) == (True, False)
    assert a.evaluate(dict(post=True), validation) == (True, True)
    assert a.evaluate(None, validation) == (False, False)
    with pytest.raises(ValueError, match="first maximum"):
        a.evaluate(dict(peak, recovered=True), validation)


@pytest.mark.parametrize(
    "var,skew,n,expected",
    [
        (1.5, 1, 5, 3),
        (1.499, 1, 5, 0),
        (1.5, 0, 5, 1),
        (1.5, 1, 4, 2),
    ],
)
def test_ordered_gates(var, skew, n, expected):
    gate = dict(variance_ratio=var, skew=skew, faint=n, accepted=expected == 3)
    assert a.cuts(dict(eligible=True, pre=gate)) == expected
    assert a.cuts(dict(eligible=False)) == -1


def test_vetoes_and_membership_preserve_all_rejection_reasons():
    good = dict(days=0.06, duration=0.03, in_transit=5, accepted=True)
    assert a.rejection(good) == ""
    bad = dict(good, days=0.02, in_transit=4, accepted=False)
    assert a.rejection(bad) == "duration veto membership"
    assert a.rejection(None) is None


def test_extra_work_includes_misses_and_drops_keep_their_denominator():
    rows = fixture_rows()
    metrics = a.summarize(rows)
    base = metrics["cases"]["depth4"]
    limited = metrics["cases"]["limit4"]
    assert base["gain"]["rate"] == 24 / 64
    assert limited["gain"]["rate"] == 23 / 64
    assert base["strategies"]["screen"]["hits"] == 0
    assert base["strategies"]["extra"]["searches"] == 48
    assert base["strategies"]["extra"]["hits"] == 24
    assert limited["strategies"]["extra"]["searches"] == 47
    assert limited["strategies"]["extra"]["confirmed"] == 3
    assert limited["strategies"]["extra"]["delegated"] == 1
    assert limited["strategies"]["all"]["rust_cpu_ns"] == 3 * (sum(range(2, 66)) - 5)
    assert metrics["sensitivity"]["hit"] == {"gained": [], "lost": [3]}
    assert metrics["sensitivity"]["screened"] == {"gained": [], "lost": []}
    assert [limited["strata"][k]["n"] for k in a.COVERAGE] == [5, 5, 54]
    for result in metrics["cases"].values():
        split = result["strategies"]
        for key, value in split["all"].items():
            if not key.endswith("_kib"):
                assert value == split["screen"][key] + split["extra"][key]
    for broken in (rows[:-1], [rows[1], *rows[1:]], rows[::-1]):
        with pytest.raises(ValueError, match="complete ordered sample"):
            a.summarize(broken)


def test_source_bootstrap_strata_and_linear_intervals():
    rows = a.split(fixture_rows())["depth4"]
    draws = a.draws(rows)
    assert draws.shape == (10_000, 64)
    np.testing.assert_array_equal(draws // 16, np.broadcast_to(np.arange(64) // 16, draws.shape))
    result = a.gain(rows, draws)
    # These counts follow analytically from the fixture's parity and first 48 labels.
    gains = ((draws < 48) & (draws % 2 != 0)).sum(axis=1) / 64
    assert (result["low"], result["high"]) == tuple(np.quantile(gains, [0.025, 0.975]))
    rows[1]["band"] = "long"
    with pytest.raises(ValueError, match="balanced strata"):
        a.draws(rows)


@pytest.fixture(scope="module")
def original():
    key = verify.registry()["cohorts"]["00"]
    return verify.archive(HERE / "cohort00.json", key["sha"])


def test_runtime_and_pair_provenance(original):
    verify.runtime(original, bridge.ORIGINAL, verify.RUN, False)
    for field in ("native", "wheel"):
        doc = deepcopy(original)
        doc["binaries"][field] = "0" * 64
        with pytest.raises(ValueError, match="release artifacts"):
            verify.runtime(doc, bridge.ORIGINAL, verify.RUN, False)
    with pytest.raises(ValueError, match="cohort00"):
        verify.archive(HERE / "cohort00.json", "0" * 64)
    pool = {}
    verify.include(pool, original, 1)
    with pytest.raises(ValueError, match="repeated pair"):
        verify.include(pool, original, 2, True)
    incomplete = verify.registry()
    incomplete["cohorts"].pop("00")
    with pytest.raises(ValueError, match="missing cohorts"):
        verify.assemble(incomplete)


def test_discovery_origin_and_magnitude_sign_are_used_on_later_data(original):
    pair = verify.Pair(0, "depth2", 1, "test", False, original["pairs"][2])
    row = a.panel([pair])[0]
    name = row["source"]
    early = signals.load()[name]
    late = signals.load(HERE / "later.csv.xz")[name]
    signal = signals.assign(0, early)
    validation = signals.prepare(late, 0, "depth2", signal, later=True)
    t = np.array([float(x["hjd"]) for x in late]) - float(early[0]["hjd"])
    half = row["days"] / 2
    inside = abs((t - row["center"] + half) % row["days"] - half) < row["duration"] / 2
    assert inside.sum() == row["phase_inside"]
    y = -validation.flux
    score = sum(int(np.sum(y < x)) - int(np.sum(y > x)) for x in y[inside])
    assert row["phase_sum"] == score
    for arm in study.ARMS:
        for clock in a.CLOCKS:
            value = sum(
                b[f"{arm}_{step}_{clock}_ns"]
                for b in a.band_records(pair)
                for step in ("grid", "search")
            )
            assert value == row[f"{arm}_{clock}_ns"]


def test_delegated_costs_stay_in_the_correct_host_and_arm():
    entry = verify.registry()["supplement"]["19"]
    doc = verify.archive(HERE / "finish19.json", entry["sha"])
    verify.runtime(doc, entry["rev"], entry["run"], True)
    pair = verify.Pair(19, "observed", entry["job"], doc["host"]["model"], True, doc["pairs"][0])
    bands = list(a.band_records(pair))
    assert [(r["route"], r["no_fit"]) for r in bands] == [("Astropy", 2398), ("Rust", 0)]
    assert bands[1]["maxima"] == 1_482_120
    assert a.clocks(pair)["rust_cpu_ns"] > bands[0]["rust_search_cpu_ns"] > 0
    with pytest.raises(ValueError, match="original route"):
        list(a.band_records(pair._replace(supplemental=False)))
