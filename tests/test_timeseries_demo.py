"""Checks for the offline comparison and for withholding a ratio on unstable controls."""

import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

import rastropy
from rastropy import _demo as demo
from rastropy import _demo_report as report
from rastropy import _probe

ROOT = Path(__file__).resolve().parents[1]


def test_observations_and_period_grid_are_the_actual_focused_subset():
    # The installed wheel test runs with an isolated path. Only this independent
    # reconstruction needs the checkout. Avoid importing any local Rastropy package.
    import csv

    rows = list(
        csv.DictReader((ROOT / "docs/benchmarks/keller_sample/epochs.csv").read_text().splitlines())
    )
    rows = [r for r in rows if r["name"] == "J1637+4917"]
    assert len({r["expid"] for r in rows}) == len(rows) == 897
    hjd, mag, error = (np.array([float(r[k]) for r in rows]) for k in ("hjd", "mag", "magerr"))
    band = np.array([r["filtercode"] for r in rows])
    reference = np.median(mag[band == "zr"])
    for key in set(band):
        mag[band == key] += reference - np.median(mag[band == key])
    t, x, s, p, d = demo.inputs()
    assert t.tobytes() == (hjd - hjd[0]).tobytes()
    assert x.tobytes() == (-mag).tobytes() and s.tobytes() == error.tobytes()
    assert d.shape == (13,) and len(p) == 8193
    np.testing.assert_allclose(d, 0.0005 * 10 ** (np.arange(13) * 0.1), rtol=5e-16, atol=0)
    expected = 1 / (10.0 + np.arange(1623598, 1631791) * (0.0005 / (0.1 * np.ptp(t))))
    np.testing.assert_array_equal(p, expected, strict=True)
    assert np.abs(p - 0.04270769).argmin() == 4096
    for a in (t, x, s, p, d):
        assert a.dtype == np.float64 and a.flags.owndata and a.flags.c_contiguous


def test_balanced_order_counts():
    plan = list(demo.schedule())
    assert len(plan) == 8
    assert plan == list(demo.schedule())
    for group in (plan[:4], plan[4:]):
        for row in group + list(zip(*group, strict=True)):
            assert Counter(row) == Counter(demo.ARMS)
        assert Counter(x for row in group for x in itertools.pairwise(row)) == Counter(
            itertools.permutations(demo.ARMS, 2)
        )


def test_short_call_sequence_balances_all_transitions_in_each_round():
    plan = list(demo.schedule("blocks"))
    assert len(plan) == 8
    assert plan == list(demo.schedule("blocks"))
    assert list(demo.schedule("blocks", 1)) == list(demo.schedule("eclipse", 2))
    for group in (plan[:4], plan[4:]):
        for column in zip(*group, strict=True):
            assert Counter(column) == Counter(demo.ARMS)
        for sequence in group:
            assert len(sequence) == 16
            pairs = itertools.pairwise([sequence[-1], *sequence])
            assert Counter(pairs) == Counter(itertools.product(demo.ARMS, repeat=2))


class OrderedCalls:
    """A synthetic timer with a 25% surcharge for following the other library."""

    method = "blocks"

    def __init__(self, corrupt=None):
        self.calls = []
        self.corrupt = corrupt

    def step(self, accelerated, copies=1, *, timed=True):
        prior = self.calls and self.calls[-1][0]
        self.calls.append((accelerated, copies, timed))
        route = dict(backend="rust", reason="measures") if accelerated else None
        cost = copies * (1 if accelerated else 10) * (5 if prior != accelerated else 4)
        result = dict(agreed=True)
        if len(self.calls) == 3:  # First untimed predecessor.
            if self.corrupt == "route":
                route = None if accelerated else dict(backend="astropy", reason="fallback")
            if self.corrupt == "result":
                result = dict(agreed=False)
        return result, route, dict(cpu=cost, wall=cost * 2) if timed else None


def test_previous_arm_effect_is_matched_with_eight_resampled_rounds():
    case = OrderedCalls()
    item = demo.measure(case)
    assert case.calls[:2] == [(False, 1, False), (True, 1, False)]
    assert len(case.calls) == 2 + 8 * 17 and len(item["visits"]) == 128
    for i, sequence in enumerate(demo.schedule("blocks")):
        before, *timed = case.calls[2 + 17 * i : 2 + 17 * (i + 1)]
        assert before == (sequence[-1] in demo.ARMS[2:], 2, False)
        assert timed == [(a in demo.ARMS[2:], 2, True) for a in sequence]
    summary = demo.summarize("blocks", item)
    for key, clock in summary.items():
        assert clock["ratio"] == [10.0] * 3 and clock["status"] == "faster"
        assert clock["controls"] == [[1.0] * 3, [1.0] * 3]
        assert clock["ms"]["rastropy"] == (4.5 if key == "cpu" else 9.0) / 1e6
    assert (
        demo.round_totals(item["visits"], "cpu")
        == [dict(astropy=360, stock_repeat=360, rastropy=36, rust_repeat=36)] * 8
    )
    # Entire rounds remain the units of resampling. A single long call stays in its group.
    item["visits"][5]["cpu"] += 1234
    totals = demo.round_totals(item["visits"], "cpu")
    assert sum(totals[0].values()) - sum(totals[1].values()) == 1234


@pytest.mark.parametrize("fault", ["route", "result"])
def test_predecessor_answer_and_dispatch_must_match(fault):
    case = OrderedCalls(fault)
    with pytest.raises(ValueError, match="changed during timing"):
        demo.measure(case)
    assert len(case.calls) == 3


@pytest.mark.parametrize("fault", ["missing", "arm", "round", "nan", "boolean", "old_format"])
def test_schedule_integrity_on_repeated_groups(fault):
    item = demo.measure(OrderedCalls())
    rows = item["visits"]
    if fault == "missing":
        rows.pop()
    elif fault == "arm":
        rows[0]["arm"] = next(x for x in demo.ARMS if x != rows[0]["arm"])
    elif fault == "round":
        rows[17]["round"] = 1
    elif fault == "nan":
        rows[2]["cpu"] = float("nan")
    elif fault == "boolean":
        rows[52]["wall"] = True
    with pytest.raises(ValueError):
        demo.summarize("blocks", item, version=1 if fault == "old_format" else 2)


@pytest.fixture(scope="module")
def answers():
    results = {}
    for method in demo.METHODS:
        case = demo.Case(method)
        original, route, time = case.step(False, timed=False)
        assert route is time is None
        candidate, route, _ = case.step(True, timed=False)
        assert demo.encode(original) == demo.encode(candidate)
        results[method] = (candidate, route)
    return results


def test_real_data_and_fallback_diagnostics(answers):
    blocks, bls = (answers[k][0] for k in demo.METHODS)
    assert len(blocks["edges"]) == 33 and len(blocks["hashes"]) == 1
    assert set(bls["hashes"]) == demo.FIELDS | {"mask"}
    assert bls["winner"] == 4096 and len(bls["inside"]) == 11 and bls["ties"] == 1
    assert len(bls["order"]) == 9
    with rastropy.use_backend("astropy"):
        for k in demo.METHODS:
            entry = demo.measure(demo.Case(k))
            assert entry["answer"] == answers[k][0] and entry["visits"] == []
            assert entry["route"]["backend"] in {"astropy", "inactive"}
            assert entry["route"]["reason"] and demo.summarize(k, entry) == {}


@pytest.mark.parametrize("bad", ["input", "model", "binding", "numpy"])
def test_changed_caller_state_is_an_error(monkeypatch, bad):
    case = demo.Case("eclipse")
    with np.errstate(**({"divide": "ignore"} if bad == "numpy" else {})):
        if bad == "input":
            case.error[0] += 1
        elif bad == "model":
            case.model.dy = case.x
        elif bad == "binding":
            monkeypatch.setattr(_probe.methods, "bls_impl", None)
        with pytest.raises(ValueError):
            case.unchanged()


@pytest.mark.parametrize(
    "issue", ["nonfinite", "alias", "type", "wrong_shape", "ownership", "score"]
)
def test_unverifiable_arrays_cannot_enter_report(issue):
    c = demo.Case("eclipse")
    result = c.fit(False)
    if issue == "nonfinite":
        result.power[0] = -np.inf
    elif issue == "alias":
        result["depth"] = result.depth_err
    elif issue == "type":
        result = dict(result)
    elif issue == "wrong_shape":
        result["period"] = result.period[:-1]
    elif issue == "ownership":
        result["depth"] = result.depth.view()
    elif issue == "score":
        result.log_likelihood[3] = result.log_likelihood[3] + 10.0
    with pytest.raises(ValueError):
        c.result(result)


def fake_visits(ns):
    return [
        dict(arm=a, round=i, cpu=ns[demo.ARMS.index(a)], wall=2 * ns[demo.ARMS.index(a)])
        for i, order in enumerate(demo.schedule(), 1)
        for a in order
    ]


@pytest.mark.parametrize(
    ("durations", "status"),
    [
        ((100, 100, 25, 25), "faster"),
        ((10, 10, 30, 30), "slower"),
        ((98, 98, 100, 100), "inconclusive"),
        ((110, 105, 95, 100), "faster"),
        ((120, 100, 50, 50), "noisy"),
        ((100, 100, 19, 21), "noisy"),
    ],
)
def test_status_and_repeat_boundaries(durations, status):
    values = demo.statistics(fake_visits(durations), "blocks", "cpu")
    assert values["status"] == status and (values["ratio"] is None) == (status == "noisy")
    assert values["ms"]["astropy"] == durations[0] / 2e6
    assert sum(x[-1] == 1.0 for x in report.lengths(values)) >= 1
    if status == "noisy":
        assert "×" not in report.gain(values)


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "reorder",
        "relabel",
        "zero",
        "fraction",
        "extra",
        "fallback",
        "bool_round",
        "mixed",
    ],
)
def test_incomplete_or_mixed_measurements_do_not_enter_summary(damage):
    rows = fake_visits((120, 120, 50, 50))
    item = dict(route=dict(backend="rust", reason="measures"), visits=rows)
    assert demo.summarize("blocks", item, version=1)["wall"]["status"] == "faster"
    if damage == "missing":
        rows.pop()
    elif damage == "reorder":
        rows[0], rows[1] = rows[1], rows[0]
    elif damage == "relabel":
        rows[-1]["round"] = 123
    elif damage == "zero":
        rows[6]["wall"] = 0
    elif damage == "fraction":
        rows[4]["cpu"] = 1.25
    elif damage == "extra":
        rows[2]["untimed"] = 0
    elif damage == "bool_round":
        rows[0]["round"] = True
    elif damage == "mixed":
        item["route"]["unknown"] = 1
    else:
        item["route"]["backend"] = "astropy"
    with pytest.raises(ValueError):
        demo.summarize("blocks", item, version=1)


def fixture(answers):
    # A fabricated timing schedule is used only for the display and corruption tests.
    methods = {}
    for k, (answer, route) in answers.items():
        entry = dict(
            answer=answer,
            route=route,
            visits=fake_visits((100_000_000, 101_000_000, 10_000_000, 10_000_000))
            if route["backend"] == "rust"
            else [],
        )
        methods[k] = dict(**entry, summary=demo.summarize(k, entry, version=1))
    return dict(
        format=1, machine=demo.machine(), data=demo.DATA, durations=demo.WIDTHS, methods=methods
    )


def test_own_report_is_replayable_and_existing_outputs_are_preserved(
    answers, tmp_path, monkeypatch, capsys
):
    root = tmp_path / "my run"
    result = fixture(answers)
    if any(not q["summary"] for q in result["methods"].values()):
        pytest.skip("Rust unavailable for a local timing comparison")
    monkeypatch.setattr(demo, "run", lambda: result)
    demo.main(["--out", str(root)])
    text = capsys.readouterr().out
    assert "Astropy" in text and "Rastropy" in text and "8,193" in text
    page = root / "compare.html"
    raw = (root / "timings.json").read_bytes()
    assert json.loads(raw) == result and report.page(result) == page.read_bytes()
    assert b"%%DATA%%" not in page.read_bytes() and b"script src=" not in page.read_bytes()
    demo.main(["--check", str(root)])
    with pytest.raises(SystemExit, match="2"):
        demo.main(["--out", str(root)])
    assert raw == (root / "timings.json").read_bytes()
    page.write_bytes(page.read_bytes() + b" ")
    with pytest.raises(SystemExit, match="1"):
        demo.main(["--check", str(root)])
    result["methods"]["blocks"]["summary"]["cpu"]["ms"]["astropy"] += 1
    with pytest.raises(ValueError, match="estimates"):
        demo.validate(result)


def test_disabled_cli_reports_both_paths_without_speed_ratios(tmp_path, monkeypatch, capsys):
    from rastropy import __main__ as cli

    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    monkeypatch.setattr(sys, "argv", ["rastropy", "demo", "--out", str(tmp_path / "result")])
    with pytest.raises(SystemExit, match="3"):
        cli.main()
    output = capsys.readouterr().out
    assert output.count("Astropy fallback") == 2 and "faster" not in output
    raw = (tmp_path / "result" / "timings.json").read_bytes()
    assert all(x["summary"] == {} for x in json.loads(raw)["methods"].values())
    assert raw == demo.encode(json.loads(raw)) + b"\n"
    demo.main(["--check", str(tmp_path / "result")])


def test_record_requires_complete_schema(answers):
    result = fixture(answers)
    for bad in (dict(result, format=True), dict(result, substituted=True)):
        with pytest.raises(ValueError, match="format"):
            demo.validate(bad)
    result["methods"]["blocks"]["extra"] = 1
    with pytest.raises(ValueError, match="example"):
        demo.validate(result)


def test_replay_new_and_original_reports(answers):
    original = fixture(answers)
    demo.validate(original)
    old_page = report.page(original)
    entry = original["methods"]["blocks"]
    original["format"] = 2
    if entry["route"]["backend"] == "rust":
        with pytest.raises(ValueError, match="incomplete"):
            demo.validate(original)
        entry["visits"] = demo.measure(OrderedCalls())["visits"]
        for row in entry["visits"]:
            for k in ("cpu", "wall"):
                row[k] *= 1_000_000
        entry["summary"] = demo.summarize("blocks", entry)
    demo.validate(original)
    page = report.page(original)
    assert b"two untimed calls" in page and b"two untimed calls" not in old_page
    assert b"%%DESIGN%%" not in page and b"%%DESIGN%%" not in old_page
    if entry["route"]["backend"] == "rust":
        assert page.count(b"<td>4.5000</td>") == 16
        assert page.count(b"<td>45.0000</td>") == 16
