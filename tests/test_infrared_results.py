"""Check paired inference, recovery counts, replay and the published WISE artifacts."""

import csv
import json
import statistics
from copy import deepcopy
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from docs.benchmarks.infrared_survey import (
    analysis,
    charts,
    convert,
    graphic,
    photometry,
    replay,
    report,
    sensitivity,
    signals,
    study,
    verify,
)
from docs.benchmarks.infrared_survey.archive import HERE


@pytest.fixture(scope="module")
def doc():
    return verify.read()


@pytest.fixture(scope="module")
def results(doc):
    return analysis.speed(doc), analysis.metrics(doc)


def test_population_includes_non_detections_and_all_permutations(doc, results):
    _, m = results
    assert m["observed"] == {
        "both": 225,
        "candidates": 238,
        "matched": 225,
        "n": 823,
        "overlap": 238,
        "passing": 778,
        "passing_candidate": 238,
        "passing_match": 225,
    }
    assert m["lost"] == 27 and m["too_short"] == 18 and m["no_run"] == 567
    assert (m["early"], m["late"]) == (8, 5)
    assert sum(h["matched"] for h in doc["scores"]["by_host"]) == 1076
    for key, n, hits in zip(signals.BINS, [18, 234, 174, 397], [0, 16, 29, 180], strict=True):
        assert (m["strata"][key]["n"], m["strata"][key]["matched"]) == (n, hits)
    matched = m["controls"]["matched"]
    assert (matched["low"], matched["median"], matched["high"]) == (5, 10, 17)
    assert matched["extrema"] == [2, 19] and matched["at_least"] == 0


@pytest.mark.parametrize("scope", ["direct", "scope"])
@pytest.mark.parametrize("metric", study.CLOCKS)
def test_paired_estimate_includes_no_warmup_and_preserves_order(doc, results, scope, metric):
    samples = [a["values"] for a in doc["rounds"] if not a["warmup"]]
    assert len(samples) == 36
    a, c, b, d = study.PAIRS[scope]
    times = {k: [r[k]["timings"][metric] for r in samples] for k in (a, c, b, d)}
    stats = results[0]["stats"][scope][metric]
    assert stats["decision"] == "Faster" and not stats["hundred"]
    draws = np.random.Generator(np.random.PCG64(3892026)).integers(36, size=(10000, 36))
    for first, second in [(a, b), (a, c), (b, d)]:
        expected = stats["ratio"] if second == b else stats["checks"][first]
        ratios = [x / y for x, y in zip(times[first], times[second], strict=True)]
        assert expected[0] == statistics.median(ratios)
        subset = np.sort(np.median(np.take(ratios, draws), axis=1))
        assert expected[1:] == pytest.approx(
            [
                0.025 * subset[249] + 0.975 * subset[250],
                0.975 * subset[9749] + 0.025 * subset[9750],
            ],
            rel=1e-13,
        )
    # Subtract integer nanoseconds first, then convert each paired
    # difference to seconds before averaging the two middle values.
    assert stats["saving"][0] == statistics.median(
        (x - y) / 1e9 for x, y in zip(times[a], times[b], strict=True)
    )


@pytest.mark.parametrize(
    "field", ["clock", "order", "visit", "output", "host", "shuffled", "score", "missing", "route"]
)
def test_changed_record_is_rejected(doc, field):
    bad = deepcopy(doc)
    run = bad["rounds"][5]
    if field == "clock":
        run["values"]["stock"]["timings"]["cpu"] += 1
    elif field == "order":
        run["order"].reverse()
    elif field == "visit":
        bad["inputs"]["lengths"][0] += 1
    elif field == "output":
        run["values"]["scope"]["digest"] = "0" * 64
    elif field == "host":
        bad["workers"]["repeat"]["pid"] = bad["workers"]["stock"]["pid"]
    elif field == "shuffled":
        bad["shuffled"][3]["outcome"]["edges"] = "0" * 64
    elif field == "score":
        bad["scores"]["by_host"][0]["matched"] += 1
    elif field == "missing":
        bad["rounds"].pop()
    else:
        run["values"]["repeat"]["rust"] -= 1
    with pytest.raises(ValueError):
        verify.verify(bad, convert.labels(HERE))


def test_processor_comparison_demands_the_correct_photometry(doc):
    full, tables, baseline = sensitivity.load()
    assert full == doc
    out = charts.verify_power(doc, tables, baseline)
    assert out["changed_scores"] == 77 and out["max_relative"] < 6e-15
    assert out["different_digests"]["edges"] == 0
    assert out["different_digests"]["file"] == 101
    assert photometry.measured_table(tables, doc) == tables["default"]
    with pytest.raises(ValueError, match="inputs"):
        replay.check_replay(doc, baseline)
    tables["default"]["visits"] = "0" * 64
    with pytest.raises(ValueError, match="no matching"):
        photometry.measured_table(tables, doc)


def test_two_conversions_keep_all_host_decisions_including_shuffles(doc):
    baseline = sensitivity.load()[-1]
    report = verify.portability(doc, baseline)
    assert report == {
        "hosts_by_draw": 823 * 101,
        "candidates": 15_616,
        "score_changes": 5_044,
        "max_relative": 6.7445541642580956e-15,
    }
    raw = json.loads((HERE / "sensitivity.json").read_bytes())
    # Deliberately perturb the last control and the observed scores, independently.
    last = raw["records"][-1]
    for field, value in {
        "changed": [101],
        "n": 822,
        "index": 99,
        "masks_and_dates": [last["masks_and_dates"][0], "f" * 64],
        "score_changes": last["shared_candidates"] + 1,
        "max_relative": float("nan"),
    }.items():
        damaged = deepcopy(raw)
        damaged["records"][-1][field] = value
        with pytest.raises(ValueError):
            verify.check_sensitivity(damaged, doc, baseline)
    raw["records"][0]["score_changes"] += 1
    with pytest.raises(ValueError, match="observed score change"):
        verify.check_sensitivity(raw, doc, baseline)


def test_conversion_rejects_unknown_magnitudes():
    tables = sensitivity.load()[1]
    with pytest.raises(ValueError, match="magnitude set"):
        photometry.expand(tables["default"], np.array([[12.0, 12.1]]))


def test_zero_and_singleton_visits_included_in_display(doc):
    page = (HERE / "compare.html").read_text()
    payload = page.split('<script id="records" type="application/json">', 1)[1].split(
        "</script>", 1
    )[0]
    entries = json.loads(payload)
    assert len(entries["stats"]["rounds"]) == 36
    total = 0
    for row, choice in zip(entries["rows"], doc["choices"], strict=True):
        p, n, passes, event = choice
        assert (row["id"], row["n"], row["passes"], row["candidate"]) == (p, n, passes, event)
        assert len(row["times"]) == len(row["exposures"]) == n
        assert (row["status"] == "short") == (n < 2)
        for band in row["band"]:
            assert len(band["flux"]) == len(band["error"]) == n
            assert all(0 <= i < n for i in band["above"])
        total += n
    assert total == 11076


def test_published_charts_and_tables(doc, results):
    s, m = results
    assert (HERE / "REPORT.md").read_text() == report.build(doc, s, m)
    assert (HERE / "recovery.csv").read_text() == analysis.host_csv(doc)
    assert (HERE / "times.csv").read_text() == analysis.timings_csv(doc)
    for suffix, mobile in (("", False), ("-mobile", True)):
        for name, image in [
            ("speed", graphic.timings(s, m, mobile=mobile)),
            ("recovery", graphic.recovery(m, mobile=mobile)),
        ]:
            assert (HERE / f"{name}{suffix}.svg").read_text() == image
            root = ET.fromstring(image)
            assert root.attrib["role"] == "img"
            assert all(root.find("{*}" + tag).text for tag in ("title", "desc"))
    with (HERE / "visits.csv").open() as src:
        visits = list(csv.DictReader(src))
    assert len(visits) == 11076 and sum(int(r["exposures"]) for r in visits) == 141705
    for line in visits:
        for band in ("w1", "w2"):
            if line[band + "_excess"] == "":
                assert not line[band + "_block_start_mjd"] and not line[band + "_baseline"]
                continue
            t = float(line["mjd"])
            assert (
                float(line[band + "_block_start_mjd"]) <= t <= float(line[band + "_block_end_mjd"])
            )
            assert float(line[band + "_error"]) > 0 and float(line[band + "_flux"]) > 0
