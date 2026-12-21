"""Freeze selection, associating the right exposures, and UTC to BJD timing arithmetic."""

import json
import math

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.utils import data, iers

from docs.benchmarks.double_wd import archive as a


@pytest.fixture(scope="module")
def stars():
    old = data.conf.allow_internet, iers.conf.auto_download
    result = a.audit()
    assert old == (data.conf.allow_internet, iers.conf.auto_download)
    return result


def test_distinct_systems_and_previously_seen_labels(stars):
    meta = json.loads(a.INDEX.read_text())["stars"]
    assert [(len(stars[k]), meta[k]["early"], meta[k]["full"]) for k in stars] == [
        (1180, 478, 1027),
        (1532, 604, 1324),
        (1670, 569, 1496),
        (2437, 665, 2090),
        (4714, 1607, 4426),
        (2309, 811, 1966),
        (1302, 358, 1086),
    ]
    assert sum(x["later"] for x in meta.values()) == 1729
    assert sum(x["warnings"] for x in meta.values()) == 91
    assert {r["name"] for r in a.targets() if r["keller"] == "yes"} == {"J1356+5705", "J1758+7642"}
    assert [r["name"] for r in a.targets() if float(r["period_days"]) > 0.1] == [
        "J0238+0933",
        "J1110+7445",
        "J1758+7642",
    ]
    for name, row in meta.items():
        narrow, wide = row["files"]["raw"], row["files"]["wide"]
        if name == "J0238+0933":
            assert narrow["rows"] == 439 and wide["rows"] == 1532
            assert row["max_pair_arcsec"] < 0.10 and len(row["object_ids"]) == 8
        else:
            assert narrow["sha256"] == wide["sha256"]
        assert row["max_hjd_residual_seconds"] < 0.006
        assert row["max_pair_arcsec"] < 0.13


@pytest.mark.parametrize("index", range(7))
def test_midpoint_and_barycentric_offset_against_two_part_time(index, stars):
    star = a.targets()[index]
    rows = stars[star["name"]]
    # Cover the longest and shortest exposures, both endpoints, both chronological cuts.
    marked = {0, len(rows) - 1}
    marked.update(
        next(i for i, x in enumerate(rows) if float(x["mjd"]) >= d) for d in [58849, 60310]
    )
    marked.update(
        next(i for i, x in enumerate(rows) if x["exptime"] == d)
        for d in {x["exptime"] for x in rows}
    )
    selected = [rows[k] for k in sorted(marked)]
    observed = np.array([float(x["bjd_tdb_minus_2450000"]) for x in selected])
    seconds = np.array([float(x["exptime"]) for x in selected])
    mjd = np.array([float(x["mjd"]) for x in selected])
    with data.conf.set_temp("allow_internet", False), iers.conf.set_temp("auto_download", False):
        # Independent construction from Julian day and fraction at the center.
        midpoint = Time(
            mjd + 2400000.5, seconds / 172800, scale="utc", format="jd", location=a.SITE
        )
        delta = midpoint.light_travel_time(a.sky(star), "barycentric", ephemeris="builtin")
        bary = Time(a.EPOCH, observed, scale="tdb", format="jd")
        np.testing.assert_allclose(
            (bary - midpoint.tdb).to_value(u.s), delta.to_value(u.s), atol=0.001, rtol=0
        )
        helio = midpoint.light_travel_time(a.sky(star), "heliocentric", ephemeris="builtin")
        reported = Time([float(x["hjd"]) for x in selected], scale="utc", format="jd")
        err = (reported - midpoint).to_value(u.s) - helio.to_value(u.s)
        assert np.max(np.abs(err)) < 0.01
        assert np.min(np.abs(err + seconds / 2)) > 14
    assert all(0 < int(x["expid"]) and math.isfinite(float(x["mag"])) for x in selected)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("exptime", "0", "metadata"),
        ("hjd", "2458215.1", "heliocentric"),
        ("filtercode", "g", "selection"),
        ("mag", "nan", "finite"),
        ("magerr", "-1", "metadata"),
        ("mjd", "58193.5", "chronological"),
        ("catflags", "32768", "selection"),
        ("programid", "4", "selection"),
        ("name", "source", "assignment"),
    ],
)
def test_reject_changed_exposure(stars, field, value, reason):
    target = a.targets()[0]
    group = stars[target["name"]][:20]
    changed = [dict(group[0], **{field: value}), *group[1:]]
    with pytest.raises(ValueError, match=reason):
        a.measure(changed, target)


def test_duplicate_exposure_wrong_position_and_incomplete_sequence(stars):
    t = a.targets()[0]
    rows = stars[t["name"]][:20]
    with pytest.raises(ValueError, match="independent exposures"):
        a.measure(rows + [rows[-1]], t)
    with pytest.raises(ValueError, match="object positions"):
        a.instrument(rows + [dict(rows[0], oid="222", ra="10")], a.sky(t))
    with pytest.raises(ValueError, match="chronological"):
        a.measure(rows[::-1], t)


@pytest.mark.parametrize("key", ["SAMPLE", "INDEX", "TARGETS"])
def test_tampered_files_fail_before_timing(key, tmp_path, monkeypatch):
    changed = tmp_path / key
    changed.write_bytes(getattr(a, key).read_bytes() + b" ")
    monkeypatch.setattr(a, key, changed)
    with pytest.raises(ValueError):
        a.audit(times=False)
