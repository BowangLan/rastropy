"""Cross-CPU identity, stable ordering and inclusive score thresholds."""

import csv
import io
import json
import math
from itertools import pairwise

import pytest

from docs.benchmarks.wise_platform import evidence, reconstruct, scores


@pytest.fixture(scope="module")
def records():
    return evidence.read()


def test_replay_and_all_three_outputs(records):
    assert len(records) == 6
    assert scores.report(records) == (evidence.HERE / "scores.csv").read_bytes()
    systems = scores.record(records)
    assert len(systems) == 3
    assert sorted(s["observed"]["exposure_flux"]["changed"] for s in systems.values()) == [
        0,
        14093,
        14208,
    ]
    csvs = set()
    for k, v in records.items():
        modes = v["report"]["observations"]
        assert set(modes) == {"default", "restricted", "native"}
        csvs.add(modes["native"]["result"]["file"])
        assert v["counts"]["native"]["changed"] == (0 if k in ("x86311", "x86312") else 77)
        assert v["counts"]["native"]["max_ulp"] in (0, 37)
    assert len(csvs) == 3
    assert {x["csv"] for x in systems.values()} == csvs


def test_count_all_disagreeing_thresholds_by_stepping_one_double_at_a_time(records):
    rows = scores.levels(records)
    assert all(a["low_excluded"] > b["high_included"] for a, b in pairwise(rows))
    count = changed = arm_pair = 0
    cuts = set()
    for i, row in enumerate(rows, 1):
        a, b, c = row["x86"], row["arm"], row["apple"]
        arm_pair += int(b != c)
        assert row["rank"] == i

        def votes(cut):
            return sum(x >= cut for x in (a, b, c))

        lo, hi = min(a, b, c), max(a, b, c)
        assert lo == row["low_excluded"] and hi == row["high_included"]
        assert votes(lo) == 3 and votes(math.nextafter(hi, math.inf)) == 0
        steps = 0
        while lo < hi:
            lo = math.nextafter(lo, math.inf)
            assert 0 < votes(lo) < 3
            cuts.add(lo)
            steps += 1
        assert steps == row["binary64_cuts"]
        count += steps
        changed += int(steps > 0)
    assert (count, changed, arm_pair) == (295, 78, 2)
    assert len(cuts) == count and max(r["binary64_cuts"] for r in rows) == 37
    assert rows[15]["parent"] == 220885


@pytest.mark.parametrize("field", ["score", "date", "passes", "parent"])
def test_changing_a_result_fails_the_file_comparison(records, field):
    doc = records["x86312"]["report"]
    path = evidence.ARCHIVE / (doc["observations"]["native"]["result"]["file"] + ".csv")
    raw = path.read_bytes()
    table = csv.DictReader(io.StringIO(raw.decode("ascii")))
    rows = list(table)
    first = next(r for r in rows if r["date"])
    if field == "parent":
        first["parent"] = rows[1]["parent"]
    elif field == "passes":
        first[field] = str(1 - int(first[field]))
    else:
        first[field] = repr(math.nextafter(float(first[field]), math.inf))
    out = io.StringIO()
    save = csv.DictWriter(out, fieldnames=table.fieldnames, lineterminator="\n")
    save.writeheader()
    save.writerows(rows)
    with pytest.raises(ValueError):
        evidence.compare_files(raw, out.getvalue().encode(), doc["comparisons"]["native"])


def test_untrusted_archive_metadata(tmp_path, monkeypatch):
    m = reconstruct.index()
    m["flux-macos-15"]["files"]["3.12/native.csv"] = "f" * 64
    (tmp_path / "index.json").write_text(json.dumps(m))
    monkeypatch.setattr(reconstruct, "ARCHIVE", tmp_path)
    with pytest.raises(ValueError, match="archive index"):
        reconstruct.index()
