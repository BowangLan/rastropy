"""Recompute the published double white dwarf tables and test the scoring rules."""

import csv
import io
import json
import math
from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.double_wd import analysis as a
from docs.benchmarks.double_wd import protocol, report, verify
from docs.benchmarks.eclipse_grid.study import canonical


@pytest.fixture(scope="module")
def records():
    return verify.load()


@pytest.fixture(scope="module")
def rows(records):
    return a.score(records)


@pytest.fixture(scope="module")
def times(records):
    return a.timing(records)


def test_published_files_match_the_journals(records, rows, times):
    for name, text in report.artifacts(records, rows, times).items():
        assert (protocol.HERE / name).read_bytes() == text.encode(), name


def test_wider_range_changes_no_answer_and_more_data_does(rows):
    counts = a.counts(rows)
    for year, match, half, inside in ((2019, 1, 2, 0), (2023, 3, 4, 7)):
        for design, eligible in (("standard", 4), ("extended", 7)):
            c = counts[year, design]
            assert (c["in_range"], c["match"], c["inside"]) == (eligible, match, inside)
            assert c["harmonics"] == {"half": half}
    fields = ("name", "through", "period", "duration", "center", "power")
    groups = [[tuple(r[k] for k in fields) for r in rows if r["range"] == d] for d in a.DESIGNS]
    assert groups[0] == groups[1]
    assert {r["name"] for r in rows if r["passed"]} == {"J1110+7445"}


def test_readme_numbers(records, rows, times):
    text = (protocol.HERE / "README.md").read_text()
    for (year, design), label in zip(
        a.SETTINGS, ("0.004–0.1", "0.004–0.2", "0.004–0.1", "0.004–0.2"), strict=True
    ):
        t = times[year, design, "cpu"]
        c = a.counts(rows)[year, design]
        half = c["harmonics"]["half"]
        ratio, low, high = t["ratio"]
        assert t["decision"] == "Faster"
        assert (
            f"| Through {year} | {label} days | {c['match']} | {half} | {7 - c['match'] - half} | "
            f"{t['stock'] / 60:.1f} min | {t['rust'] / 60:.1f} min | "
            f"**{ratio:.2f}×** ({low:.2f}–{high:.2f}) |"
        ) in text
    for star in protocol.STARS:
        old, new = (
            f"{r['offset']:+,.1f} s".replace("-", "−")
            for r in rows
            if r["name"] == star and r["range"] == "standard"
        )
        assert f"| {star} | {old} | **{new}** |" in text
    memory = a.memory(records)
    assert f"{memory['stock']:.1f} MiB with Astropy and {memory['rust']:.1f} MiB" in text
    # The through-2023 Rust search costs less than the narrower Astropy search through 2019.
    assert times[2023, "extended", "cpu"]["rust"] < times[2019, "standard", "cpu"]["stock"]


def test_offsets_against_a_direct_search_over_cycles(rows):
    targets = {t["name"]: t for t in a.targets()}
    for r in rows:
        t = targets[r["name"]]
        n = np.arange(-200_000, 200_000)
        eclipses = t["epoch"] + n * t["period"]
        reference = eclipses[np.argmin(np.abs(eclipses - a.EPOCH))]
        centers = r["center"] + n * r["period"]
        nearest = centers[np.argmin(np.abs(centers - reference))]
        assert (nearest - reference) * 86400 == pytest.approx(r["offset"], abs=1e-3)
        assert r["inside"] == (abs(nearest - reference) < r["duration"] / 2)


def test_interval_enumerates_every_resample():
    rng = np.random.default_rng(3862026)
    x, y = rng.uniform(1, 9, (2, 7))
    ratio, low, high = a.interval(x, y)
    assert ratio == pytest.approx(x.sum() / y.sum(), rel=1e-15)
    idx = np.stack(np.unravel_index(np.arange(7**7), (7,) * 7), axis=1)
    values = np.sort(x[idx].sum(axis=1) / y[idx].sum(axis=1))
    for q, end in ((0.025, low), (0.975, high)):
        assert end == pytest.approx(values[math.ceil(q * 7**7) - 1], rel=1e-14)
    assert a.interval(3 * y, y) == pytest.approx((3, 3, 3))


def test_match_requires_range_and_the_fixed_step():
    target = dict(name="test", period=0.13, epoch=0.0, new=True)
    df = a.step(0.13, 600.0)
    assert a.band_of(0.13) == "extension" and a.step(0.3, 600.0) is None
    peak = dict(band="extension", period=1 / (1 / 0.13 + 0.99 * df), power=2.0)
    ties = np.array([[3.0, peak["period"], 0.0, 0.01]])
    import base64
    import zlib

    blank = dict(peak=dict(peak, power=1.0))
    band = dict(
        peak=dict(peak, index=3, transit_time=0.0, duration=0.01),
        maxima=1,
        points=base64.b64encode(zlib.compress(ties.tobytes())).decode(),
    )
    science = dict(
        standard=peak,
        extended=peak,
        span=2400.0,
        bands=dict(short=blank, long=blank, extension=band),
    )
    wide = a.recovery(target, science, "extended", 600.0)
    # Four times the time span makes the step four times finer.
    assert wide["match"] and wide["tied"] and not wide["strict"]
    narrow = a.recovery(target, science, "standard", 600.0)
    assert not narrow["in_range"] and not narrow["match"] and not narrow["strict"]
    peak["period"] = 1 / (1 / 0.13 + 1.01 * df)
    band["points"] = base64.b64encode(
        zlib.compress(np.array([[3.0, peak["period"], 0.0, 0.01]]).tobytes())
    ).decode()
    band["peak"]["period"] = peak["period"]
    assert not a.recovery(target, science, "extended", 600.0)["match"]
    peak["period"] = band["peak"]["period"] = 0.065
    band["points"] = base64.b64encode(
        zlib.compress(np.array([[3.0, 0.065, 0.0, 0.01]]).tobytes())
    ).decode()
    assert a.recovery(target, science, "extended", 600.0)["harmonic"] == "half"


@pytest.mark.parametrize("change", ["fallback", "science", "warning", "order", "missing"])
def test_decoder_rejects_altered_journals(change):
    raw = (protocol.HERE / "full0.jsonl").read_bytes()
    verify.decode(raw, 0)
    events = [json.loads(x) for x in raw.splitlines()]
    result = events[4]["result"]
    assert result["arm"] == "rust"
    if change == "fallback":
        result["route"]["long"].update(accepted=98, declined=1)
    elif change == "science":
        result["science"]["bands"]["long"]["fields"]["depth"] = "0" * 64
    elif change == "warning":
        result["warnings"].append(["RuntimeWarning", "test"])
    elif change == "order":
        events[1:5] = [*deepcopy(events[3:5]), *deepcopy(events[1:3])]
    else:
        del events[-2]
    with pytest.raises(ValueError):
        verify.decode(b"".join(canonical(e) + b"\n" for e in events), 0)


def test_costs_table_has_every_process(records, times):
    data = list(csv.DictReader(io.StringIO(report.visits(records))))
    assert len(data) == 56
    for year in protocol.YEARS:
        expected = times[year, "extended", "cpu"]["stock"]
        total = sum(
            int(v)
            for r in data
            if r["arm"] in ("stock", "control") and int(r["through"]) == year
            for k, v in r.items()
            if k.endswith("_cpu_ns")
        )
        assert total / 2e9 == pytest.approx(expected, rel=1e-12)
