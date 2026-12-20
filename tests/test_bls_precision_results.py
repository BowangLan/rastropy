"""Trace numerical sensitivity to the individual observed exposures on both grids."""

import csv
import json
import re
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.bls_precision import analysis, charts, study, verify
from docs.benchmarks.bls_precision.study import HERE, original
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module")
def checked():
    pairs = verify.pairs()
    rows = analysis.records(pairs)
    return rows, analysis.results(rows)


def test_all_original_source_grids_and_tolerance(checked):
    rows, total = checked
    assert len(rows) == 33 and total["in_range"] == 15
    assert total["trials"] == 428_950_215 and total["epochs"] == 20_879
    assert total["duplicates"] == 0
    assert 0.4945 <= total["max_steps"] < 0.5
    assert total["changes"] == dict(
        mask=6, band=0, index=9, pair=9, peak=10, period=33, post=0, matches=0, multiplicity=3
    )
    assert total["concordance"] == [[24, 0], [3, 6]]
    assert total["matches"] == [5, 5] and total["changed_match"] == 0
    assert total["post"] == [25, 25]
    assert total["by_band"]["short"]["mask"] == 22
    assert total["by_band"]["long"]["mask"] == 6
    original_matches = {r["name"] for r in rows if r["compared"] and r["first"]["direct"]}
    rounded_matches = {r["name"] for r in rows if r["compared"] and r["second"]["direct"]}
    assert original_matches == rounded_matches


def test_reconstruct_each_mask_and_each_changed_exposure(checked):
    rows, total = checked
    assert (total["shared"], total["lost"], total["added"]) == (3038, 37, 35)
    with (HERE / "changed.csv").open() as f:
        records = list(csv.DictReader(f))
    by_id = {(r["name"], r["exposure"]): r for r in records}
    assert len(by_id) == len(records) == 72
    for r in rows:
        assert r["changed"]["mask"] == bool(r["delta"])
        where = {p[0] for p in r["points"] if p[4] != p[5]}
        assert where == {v["position"] for v in r["delta"]}
        assert sum(p[4] for p in r["points"]) == r["first"]["count"]
        assert sum(p[5] for p in r["points"]) == r["second"]["count"]
        for v in r["delta"]:
            actual = by_id.pop((r["name"], v["exposure"]))
            for key, value in v.items():
                assert str(value) == actual[key]
            assert (abs(v["before"]) < 0.5) != (abs(v["after"]) < 0.5)
            assert v["added"] == (abs(v["after"]) < 0.5)
    assert not by_id
    assert total["same_size_different_mask"] == 1
    row = next(r for r in rows if r["name"] == "J1513+7037")
    assert row["lost"] == row["added"] == 1


def test_a_different_frequency_index_can_select_the_same_data(checked):
    rows, _ = checked
    target = {r["name"]: r for r in rows}
    a, b = target["NZ_Boo"], target["J1901+5309"]
    for r in (a, b):
        assert r["second"]["index"] == r["first"]["index"] - 1
    assert a["shared"] == 32 and not a["delta"]
    assert b["first"]["count"] == 44 and b["second"]["count"] == 39 and b["lost"] == 5


@pytest.mark.parametrize("field", ["index", "power", "mask", "period", "input", "host"])
def test_altered_record_or_state_is_not_accepted(field):
    doc = deepcopy(verify.read(0))
    band = doc["science"]["bands"]["long"]
    if field == "index":
        band["winner"] += 1
    elif field == "power":
        band["peak"] = float(np.nextafter(band["peak"], np.inf))
    elif field == "period":
        band["projection"]["original"] = "0" * 64
    elif field == "input":
        band["input_sha256"] = "0" * 64
    elif field == "host":
        doc["host"]["cpus"] = [0, 1]
    else:
        band["sha256"]["mask"] = "0" * 64
    for visit in doc["visits"]:
        visit["output"] = digest(canonical(doc["science"]))
    with pytest.raises(ValueError):
        study.verify(doc, 0)


def test_read_guards_integrity(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        verify.read(False)
    monkeypatch.setattr(verify, "HERE", tmp_path)
    (tmp_path / "cast00.json").write_bytes((HERE / "cast00.json").read_bytes() + b" ")
    with pytest.raises(ValueError, match="record hash"):
        verify.read(0)
    assert original.REVISION != verify.REVISION


def test_reader_and_tables_are_derived_from_the_measurements(checked):
    rows, total = checked
    files = charts.emit(rows, total)
    for key, expected in files.items():
        assert (HERE / key).read_bytes() == expected.encode()
    raw = re.search(r'id="records">(.*?)</script>', files["compare.html"])[1]
    assert json.loads(raw) == dict(rows=rows, total=total)
    for name in ("membership.svg", "membership-mobile.svg"):
        root = ElementTree.fromstring(files[name])
        text = "".join(root.itertext())
        assert "6 of 33" in text and "9 of 33" in text
        assert "72 observations" in text
        assert len(root.findall('.//{*}rect[@class="change"]')) == 9 + 6 + 1
