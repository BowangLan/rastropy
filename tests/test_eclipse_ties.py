"""Changing the representation of equal maxima must not change the experiment."""

import base64
import json
from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.development275.schedule import sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import study
from docs.benchmarks.eclipse_selection.completion import bridge, ties, worker


def test_first_supplement_had_no_completed_visit():
    path = bridge.HERE / "attempt-446b377.jsonl"
    assert sha(path) == "9e0455fd431d9a61c18b3a7ce7b4a31cc705178b829fc5ffac2d878ff04af123"
    doc = json.loads(path.read_bytes())
    assert doc["run"] == "50686096607" and doc["attempt"] == "1"
    assert doc["pairs"] == [] and not doc["complete"]
    assert doc["index"] == 19 and doc["start"] == 0
    assert doc["host"]["revision"] == "446b377db86d95814f01cf3311892d21577642a9"


@pytest.fixture
def example():
    series, meta = study.inputs(19, "observed", *study.rows(19, False), False)
    # Preserve the outlier, shorten the baseline for a small fully enumerable grid.
    series = series._replace(time=series.time * (0.025 / series.time[-1]))
    meta["fingerprint"] = digest(np.stack(series[:3]))
    return series, meta


def search(series):
    return {key: worker.band_search(series.time, series.flux, key, None)[0] for key in study.BANDS}


def test_ordinary_and_bitmaps_include_identical_ties_masks_and_decisions(example, monkeypatch):
    series, meta = example
    raw = search(series)
    monkeypatch.setattr(ties, "LIMIT", 0)
    packed = search(series)
    assert max(v["ties"]["count"] for v in packed.values()) > 1
    for key, b in packed.items():
        bridge.check_band(series, key, b, True)
        reference = raw[key]
        expected = reference["ties"]
        assert canonical(reference | {"ties": b["ties"]}) == canonical(b)
        assert b["ties"]["first"] == expected[0]
        ids = ties.indices(b)
        assert ids.tolist() == [k["index"] for k in expected]
        assert ties.tied_trials(key, b, ids).tolist() == [k["days"] for k in expected]
        masks = np.unpackbits(
            ties.memberships(b), bitorder="little", count=len(series.time), axis=1
        ).astype(bool)
        assert [digest(m) for m in masks] == [k["mask"] for k in expected]
    win = study.decide(raw, None)["selected"]
    frequency = raw[win]["ties"][-1]["days"]
    for signal in (None, {"period": frequency}, {"period": 0.009876543}):
        expected = study.decide(raw, signal)
        assert canonical(ties.decide(packed, signal)) == canonical(expected)
        scenario = meta | {"injection": signal}
        result = dict(inputs=scenario, bands=packed, decision=expected)
        ties.check_science(result, series, scenario)
    assert ties.decide(packed, {"period": frequency})["closest_tied_steps"] == 0
    result = dict(inputs=meta, bands=packed, decision=study.decide(raw, None))
    result["decision"]["maxima"] += 1
    with pytest.raises(ValueError, match="decision"):
        ties.check_science(result, series, meta)


def test_tie_in_other_band_counts_even_when_short_band_wins(example, monkeypatch):
    series, _ = example
    raw = search(series)
    monkeypatch.setattr(ties, "LIMIT", 0)
    packed = search(series)
    for data in (raw, packed):
        data["long"]["peak"] = data["short"]["peak"]
    expected = {"period": raw["long"]["ties"][-1]["days"]}
    assert ties.decide(packed, expected) == study.decide(raw, expected)
    assert ties.decide(packed, expected)["selected"] == "short"


def test_altered_tied_outputs_are_detected(example, monkeypatch):
    series, _ = example
    monkeypatch.setattr(ties, "LIMIT", 0)
    sample = max(search(series).items(), key=lambda item: item[1]["ties"]["count"])
    band, b = sample
    assert b["ties"]["count"] > 1
    for field in ("count", "trials", "periods_sha256", "membership", "nonfirst", "missing"):
        changed = deepcopy(b)
        data = changed["ties"]
        if field == "count":
            data["count"] -= 1
        elif field in ("trials", "membership"):
            data[field]["sha256"] = "0" * 64
        elif field == "periods_sha256":
            data[field] = "0" * 64
        elif field == "nonfirst":
            masks = ties.memberships(b).copy()
            masks[-1, 0] ^= 1
            data["membership"] = ties.pack(masks)
        else:
            changed["no_fit"] = [int(ties.indices(b)[-1])]
        with pytest.raises(ValueError):
            bridge.check_band(series, band, changed, True)


@pytest.mark.parametrize("size", [1, 7, 8, 9, 65536])
def test_length_digest_and_trailing_checks(size):
    data = np.arange(size, dtype=np.uint8)
    doc = ties.pack(data)
    np.testing.assert_array_equal(ties.unpack(doc, size), data)
    for bad_size in (size - 1, size + 1):
        with pytest.raises(ValueError):
            ties.unpack(doc, bad_size)
    more = base64.b64encode(base64.b64decode(doc["xz"]) + b"a").decode()
    with pytest.raises(ValueError):
        ties.unpack(doc | {"xz": more}, size)
