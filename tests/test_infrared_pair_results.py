"""The coverage comparison keeps both members, including empty light curves."""

import json
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from docs.benchmarks.development275.schedule import sha
from docs.benchmarks.infrared_controls import analysis, coverage, graphic, verify
from examples import infrared_search as app


def test_per_member_requirements_and_nonrecoveries():
    def row(n, m, u=False, v=False):
        return dict(host_visits=n, field_visits=m, host_flag=u, field_flag=v)

    records = [
        row(0, 0),
        row(1, 8, False, True),
        row(5, 0, True, False),
        row(2, 3, True, True),
        row(7, 4, False, True),
        row(9, 12),
    ]
    sets = coverage.conditional(records)
    assert [s["minimum"] for s in sets] == [0, 2, 4, 8]
    assert [s["pairs"] for s in sets] == [6, 3, 2, 1]
    assert [s["host"] for s in sets] == [2, 1, 0, 0]
    assert [s["field"] for s in sets] == [3, 2, 1, 0]
    assert [s["both"] for s in sets] == [1, 1, 0, 0]
    assert [s["neither"] for s in sets] == [2, 1, 1, 1]
    for s in sets:
        assert s["host_only"] + s["both"] == s["host"]
        assert s["field_only"] + s["both"] == s["field"]
        assert s["host_only"] + s["field_only"] + s["both"] + s["neither"] == s["pairs"]
    for bad in (row(0, 9, True), row(8, 1, False, True)):
        with pytest.raises(ValueError, match="without fit"):
            coverage.conditional([bad])


def test_quality_cut_order_including_error_equality_and_archive_exception():
    values = np.zeros(10, dtype=app.FIELDS)
    values["parent"] = 5
    values["mjd"] = np.arange(10) + 58000
    values["frame"] = values["qi"] = 1
    values["quality"] = b"BA"
    values["cc"] = b"00"
    values["e1"] = values["e2"] = 0.2
    values["quality"][:2] = b"BU"
    values["allwise"][0] = 1
    values["frame"][2] = 0
    values["qi"][3] = 0
    values["cc"][4] = b"01"
    values["w1"][5] = np.nan
    values["e1"][6] = np.nextafter(0.2, 1.0)
    values["e2"][7] = 0
    values["w2"][8] = np.nan
    nearest, clean = app.select(np.array([5]), values)[-2:]
    cuts = dict(coverage.quality(values, nearest))
    assert cuts["profile"].tolist() == [0, 4, 5, 6, 7, 8, 9]
    assert cuts["clean_flags"].tolist() == [0, 5, 6, 7, 8, 9]
    assert cuts["w1"].tolist() == [0, 7, 8, 9]
    assert cuts["w2"].tolist() == clean.tolist() == [0, 9]


def test_retained_sources_and_repeated_solves_are_distinct_counts():
    out = verify.verify()
    size = out["stats"]["counts"]
    assert size == dict(
        n=582,
        host_flag=116,
        field_flag=0,
        host_fit=565,
        field_fit=278,
        both_fit=276,
        host_near=109,
        field_near=0,
        attempted=241,
        preexisting=0,
        hit4=4,
        hit8=141,
        new4=4,
        new8=141,
    )
    assert out["stats"]["intervals"]["field_flag"] == [0, 0, 0]
    assert out["stats"]["wilson"][1] == pytest.approx(0.0065573, abs=0.00001)
    assert len(out["visits"]) == 36
    counts = out["checks"]["results"]
    assert sum(row["fits"] for row in counts.values()) == 2798
    assert sum(row["counts"][0] for row in counts.values()) == 15819
    for kind, estimate in (("cpu", 4.29), ("wall", 4.29), ("fit_cpu", 80.10), ("fit_wall", 80.09)):
        cost = out["costs"][kind]
        assert cost["decision"] == "Faster" and round(cost["ratio"][0], 2) == estimate
        assert all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in cost["checks"].values())
    assert (verify.HERE / "visits.csv").read_bytes() == analysis.csv_text(out["visits"]).encode()
    assert (verify.HERE / "outcomes.csv").read_bytes() == analysis.csv_text(out["rows"]).encode()
    d = json.loads((verify.HERE / "summary.json").read_bytes())
    assert coverage.conditional(out["rows"]) == d["coverage"]["subsets"]
    assert [(v["pairs"], v["host"], v["field"]) for v in d["coverage"]["subsets"]] == [
        (582, 116, 0),
        (276, 96, 0),
        (239, 86, 0),
        (205, 77, 0),
    ]
    for key in ("comparison", "coverage", "outcomes"):
        for mobile in (False, True):
            file = key + ("-mobile" if mobile else "") + ".svg"
            graphic_text = (verify.HERE / file).read_text()
            assert ET.fromstring(graphic_text).attrib["role"] == "img"
            if key == "coverage":
                assert graphic_text == graphic.retention(d["coverage"], mobile)
            else:
                assert graphic_text == getattr(graphic, key)(out, mobile=mobile)


def test_truncated_or_substituted_journals_cannot_qualify():
    raw = (verify.EVIDENCE / "journal.jsonl").read_bytes()
    with pytest.raises(ValueError, match="journal size"):
        verify.journal(raw[: raw.rfind(b"\n", 0, -1)])
    with pytest.raises(ValueError, match="seal"):
        verify.journal(raw.replace(b'"arm":"stock"', b'"arm":"rust"', 1))
    with pytest.raises(ValueError, match="SHA256"):
        verify.verify(expected="0" * 64)


def test_two_hosts_may_have_different_fluxes_and_the_same_boundaries():
    path = verify.HERE / "photometry.json"
    assert sha(path) == "411ecaf7fbef2f47e2991230c77112e7c7fe05c007664b61f23227f7577e07c8"
    record = json.loads(path.read_bytes())
    assert record["journal"] == verify.JOURNAL and record["revision"] == verify.REVISION
    d = record["results"]
    assert d["flux"]["changed"] == 1026 and d["error"]["changed"] == 1418
    assert d["visits"] != d["recorded"]
    for k in ("original", "add4", "add8"):
        assert d[k]["changed_candidates_or_dates"] == 0
        assert d[k]["changed_edge_arrays"] == 0 and d[k]["changed_variability_flags"] == 0
    assert d["original"]["changed_scores"] == 33
    assert d["add8"]["changed_scores"] == 43
