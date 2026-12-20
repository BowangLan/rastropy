"""Exercise the population search without testing on the selected observations."""

from collections import Counter
from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import study, worker
from docs.benchmarks.eclipse_selection.signals import CASES
from docs.benchmarks.period_checks import check_window
from examples import keller_population as search


def test_paired_schedule():
    targets = set()
    for shard in range(16):
        plan = study.schedule(shard)
        assert len(plan) == 24
        for case in CASES:
            orders = Counter(order for _, k, order in plan if k == case)
            assert orders == {("stock", "rust"): 2, ("rust", "stock"): 2}
        for i, k, _ in plan:
            assert (i, k) not in targets
            targets.add((i, k))
    assert targets == {(i, k) for i in range(64) for k in CASES}
    for shard in (-1, 16, 0.0, True):
        with pytest.raises(ValueError):
            study.schedule(shard)


def test_synthetic_ineligible_scenario():
    name, data = study.rows(0, True)
    unseen, _ = study.inputs(0, "limit4", name, data, True)
    assert unseen.info["eligible"] and unseen.info["affected"] == 0
    name, data = study.rows(1, True)
    data = [r | {"limitmag": 17.0} for r in data]
    n, info = study.inputs(1, "limit4", name, data, True)
    assert not info["info"]["eligible"] and n.time is None
    science = dict(inputs=info, bands={}, decision=None)
    study.check_science(science, n, info)
    with pytest.raises(ValueError):
        study.check_science(science | {"decision": {}}, n, info)
    with pytest.raises(ValueError):
        study.check_science(science | {"bands": {"long": {}}}, n, info)


@pytest.fixture(scope="module")
def two_grids():
    name, data = study.rows(1, True)
    for r in data:
        # A six-hour baseline keeps this unit test cheap and covers the same code.
        r["hjd"] = 2458200 + (r["hjd"] - 2458200) / 24
    series, meta = study.inputs(1, "depth4", name, data, True)
    bands, clocks = {}, {}
    for band in search.BANDS:
        bands[band], clocks[band] = worker.band_search(series.time, series.flux, band, None)
    science = dict(inputs=meta, bands=bands, decision=study.decide(bands, meta["injection"]))
    visit = dict(pid=1, kib=1000, outcome=digest(canonical(science)), clocks=clocks, arm="stock")
    return series, meta, science, visit


def test_stock_path_and_malformed_evidence(two_grids):
    series, meta, science, visit = two_grids
    study.check_science(science, series, meta)
    study.check_visit(visit, "stock", science)
    assert visit["clocks"]["long"]["route"] is None
    for name, result in science["bands"].items():
        for full in (True, False):
            check_window(name, series.time, series.flux, result, full)
        rejected = deepcopy(result)
        rejected["candidate"]["depth"] += 0.01
        with pytest.raises(ValueError, match="candidate"):
            check_window(name, series.time, series.flux, rejected)
        model, periods, widths, _ = search.prepare(series.time, series.flux, name)
        trial = model.power(periods, widths)
        assert result["winner"] == np.argmax(trial.power)
        for key in study.SCIENCE:
            assert result["sha256"][key] == digest(trial[key])
        for key, value in (
            ("oversample", 9),
            ("sizes", [0, 0, 1]),
            ("df", 0),
            ("widths", []),
            ("input_sha256", "0" * 64),
            ("peak", 0.0),
            ("ties", []),
            ("winner", result["winner"] + 1),
            ("layouts", {}),
            ("inside", result["inside"] + 1),
            (
                "candidate",
                result["candidate"]
                | {"center": result["candidate"]["center"] + 0.25 * result["candidate"]["days"]},
            ),
            ("sha256", result["sha256"] | {"mask": "0" * 64}),
        ):
            with pytest.raises(ValueError):
                study.check_band(name, result | {key: value}, series)
    for field in ("case", "injection", "fingerprint", "info"):
        with pytest.raises(ValueError):
            study.check_science(science, series, meta | {field: None})
    for change in ("route", "time", "digest", "process", "memory", "band"):
        s = deepcopy(visit)
        if change == "route":
            s["clocks"]["long"]["route"] = [0, 1, 0, True]
        elif change == "time":
            s["clocks"]["short"]["search"][1] = -1
        elif change == "digest":
            s["outcome"] = "0" * 64
        elif change == "process":
            s["pid"] = 0
        elif change == "memory":
            s["kib"] = 0
        else:
            del s["clocks"]["short"]
        with pytest.raises(ValueError):
            study.check_visit(s, "stock", science)


def test_first_winner_is_fixed_before_scoring():
    def band(power, periods):
        return dict(
            df=1.0,
            peak=power,
            candidate=dict(days=periods[0], accepted=True),
            ties=[dict(days=p) for p in periods],
        )

    signal = dict(period=0.01)
    data = {"long": band(1.0, [0.01]), "short": band(1.0, [0.005, 0.01])}
    out = study.decide(data, signal)
    assert out["selected"] == "short" and out["maxima"] == 3
    assert out["closest_tied_steps"] == out["half_period_steps"] == 0
    assert not out["direct"] and not out["recovered"]
    data["long"] = band(2.0, [1 / 99])
    # The reciprocal rounds to 98.99999999999999. Do not add a tolerance.
    outside = study.decide(data, signal)
    assert outside["steps"] > 1 and not outside["direct"]
    data["long"] = band(2.0, [1 / 81])
    signal = dict(period=1 / 82)
    # Exactly one step is in range. An independent post-search veto still applies.
    assert study.decide(data, signal)["recovered"]
    data["long"]["candidate"]["accepted"] = False
    out = study.decide(data, signal)
    assert out["steps"] == 1 and out["direct"] and not out["recovered"]
    assert study.decide(data, None) == dict(selected="long", post=False, maxima=1)


def test_discovery_only_opens_early_data(monkeypatch):
    from docs.benchmarks.eclipse_selection import signals

    paths = []
    real = signals.lzma.open

    def discovery(path, *args, **kwargs):
        paths.append(path.name)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(signals.lzma, "open", discovery)
    source, data = study.rows(0, False)
    for case in CASES:
        series, meta = study.inputs(0, case, source, data, False)
        assert meta["name"] == source and series.info["original"] == len(data)
        if case in ("observed", "shuffled"):
            assert meta["injection"] is None
    assert paths == ["epochs.csv.xz"]


def test_selection_windows_and_actual_population():
    from docs.benchmarks.eclipse_selection import audit, signals

    report = audit.inspect(audit.HERE)
    assert report["status"]["included"] == 64
    assert sum(report["status"].values()) == report["positions"]
    assert report["discovery"] >= 6400 and sum(report["follow_up"].values()) == 64
    discovery = signals.load()
    for index, name in enumerate(signals.sources()):
        obs = discovery[name]
        s = signals.assign(index, obs)
        real = signals.prepare(obs, index, "observed", s)
        fake = signals.prepare(obs, index, "shuffled", s)
        a = signals.prepare(obs, index, "depth4", s)
        b = signals.prepare(obs, index, "limit4", s)
        np.testing.assert_array_equal(np.sort(real.flux), np.sort(fake.flux))
        assert real.info["pre"]["accepted"] == fake.info["pre"]["accepted"]
        assert a.info["affected"] == b.info["affected"] >= b.info["lost"]
        assert b.info["n"] + b.info["lost"] == len(obs)
        if b.info["lost"] == 0:
            np.testing.assert_array_equal(a.flux, b.flux)
            np.testing.assert_array_equal(a.error, b.error)
            np.testing.assert_array_equal(a.time, b.time)
