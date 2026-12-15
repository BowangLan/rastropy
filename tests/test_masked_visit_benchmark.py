"""Selection, hidden values and measurement controls for ZTF variability."""

import shutil
from copy import deepcopy

import numpy as np
import pytest
from astropy.table import MaskedColumn, Table

from benchmarks import masked_visits as study
from docs.benchmarks.development273 import report


def test_twenty_visit_cut_keeps_entire_sources():
    rows = np.repeat([10, 11, 12, 13], [20, 19, 23, 21])
    mag = np.arange(len(rows), dtype="f4")
    bad = (rows == 13) | np.isin(mag, [39, 42, 61])
    mag[42] = np.nan
    ids = np.array([42, 11, 3, 1])[rows - 10]
    selected = study.select(dict(object_row=rows, valid=~bad, objectid=ids, mag=mag))
    keep = np.isin(rows, [10, 12])
    for value, expected in zip(selected, (ids, mag, bad), strict=True):
        assert value.dtype == expected.dtype
        assert value.tobytes() == expected[keep].tobytes()
    assert len(selected[0]) == 43 and selected[2].sum() == 3


def test_selection_preserves_order_units_and_hidden_payloads():
    # A constant, a variable and a constant with one isolated outlier.
    ids = np.tile([19, 1, 4], 22)
    values = np.full(66, 17.0, dtype="f4")
    values[1::6] = 18
    values[2] = 50
    values[-6:] = 99
    mag = MaskedColumn(values, mask=values == 99, unit="mag")
    t = Table({"objectid": ids, "mag": mag})
    before = study.state(t)
    grouped = t.group_by("objectid")
    summaries = study.scatter_catalog(grouped.groups)
    keep, catalog = study.screen(*summaries)
    assert study.state(t) == before
    assert keep.tolist() == [True, False, False]
    assert catalog.colnames == ["objectid", "std", "mad_std", "mean", "median", "clipped_std"]
    assert catalog["objectid"].tolist() == [1]
    assert all(s["mag"].unit == "mag" for s in summaries)
    for name, value in zip(catalog.colnames[1:], [0.5, 0.7413011, 17.5, 17.5, 0.5], strict=True):
        # Astropy retains the unit on the triple. Unpacking its transpose
        # before insertion into the catalog loses the unit on those columns.
        unit = "mag" if name in ("std", "mad_std") else None
        assert catalog[name].unit == unit and not catalog[name].mask.any()
        assert catalog[name][0] == pytest.approx(value)
    obs = study.observe(t, 70, grouped, summaries, keep, catalog)
    assert obs["visits"] == 66 and obs["masked"] == 6 and obs["sources"] == 3
    assert obs["selected"] == 1 and obs["input"] == before
    np.asarray(t["mag"])[-1] += 1
    assert t["mag"].mask[-1] and study.state(t) != before
    with pytest.raises(ValueError, match="incorrect selection"):
        study.observe(t, 70, grouped, summaries, ~keep, catalog)


@pytest.mark.parametrize("tier", study.TIERS)
def test_balanced_blocks(tier):
    rows = list(study.schedule(tier))
    assert rows[:3] == [(0, arm) for arm in study.ARMS]
    for first in (1, 4, 7):
        runs = [[arm for k, arm in rows if k == n] for n in range(first, first + 3)]
        for group in [*runs, *zip(*runs, strict=True)]:
            assert len(group) == 3 and set(group) == set(study.ARMS)


def test_paired_bootstrap_and_unstable_control():
    # All three arms share a large, deliberately uneven round effect.
    base = np.array([3, 4, 2, 3, 6, 7, 8, 5, 8]) * 10**9
    data = report.compare([base, base, base / 100])
    assert data["control"] == [1, 1, 1]
    assert data["speed"] == [100, 100, 100]
    assert data["decision"] == "100×"
    assert report.compare([base, base, base / 99])["decision"] == "gain"
    assert report.compare([base, base, base])["decision"] == "no gain established"
    assert report.compare([base, base * 1.1, base / 120])["decision"] == "inconclusive"
    with pytest.raises(ValueError, match="invalid"):
        report.compare([base, base, base * np.nan])


def test_detect_drift_including_the_unscored_round():
    ref = dict(
        scientific=dict(
            summaries=dict.fromkeys(study.CALLS, "sha256"),
            raw=5100,
            visits=5000,
            masked=1000,
            sources=200,
            selected=5,
        ),
        warnings=[],
        versions=["python", "astropy", "numpy", "arrow"],
        elapsed_ns=5000,
        catalog_ns=3000,
        callbacks_ns=1500,
        cpu_ns=4900,
        rss_kib=4096,
    )
    rows = [
        dict(
            **deepcopy(ref),
            index=i,
            tier="medium",
            arm=arm,
            native="native" if arm == "rust" else None,
            dispatch=deepcopy(report.ROUTES) if arm == "rust" else [],
        )
        for i, arm in study.schedule("medium")
    ]

    def check(sample):
        report.check_rows(sample, "medium", "native")

    check(rows)
    with pytest.raises(ValueError, match="missing"):
        check(rows[:-1])
    with pytest.raises(ValueError, match="order"):
        check(rows[::-1])
    for index, edits in (
        (0, dict(warnings=[["UserWarning", "masked"]])),
        (1, dict(dispatch=report.ROUTES)),
        (2, dict(native="other")),
        (2, dict(dispatch=report.ROUTES[1:])),
        (2, dict(dispatch=report.ROUTES[:-1])),
        (13, dict(catalog_ns=5001)),
        (20, dict(rss_kib=0)),
        (-1, dict(versions=["another"])),
    ):
        copy = deepcopy(rows)
        copy[index].update(edits)
        with pytest.raises(ValueError):
            check(copy)
    rows[-1]["scientific"]["summaries"]["std"] = "different"
    with pytest.raises(ValueError, match="drift"):
        check(rows)


def test_fits_example_keeps_magnitude_unit_and_three_statistics(tmp_path):
    from examples.visit_scatter import scatter

    n = 128 * 24
    ids = np.arange(n) // 24
    values = np.tile([15.0, 15.25, 15.5, 15.75], n // 4).astype("f4")
    mag = MaskedColumn(values, mask=np.arange(n) % 4 == 3, unit="mag")
    path = tmp_path / "visits.fits"
    Table(dict(objectid=ids, mag=mag, extra=ids)).write(path)
    original = Table.read(path, format="fits", memmap=False)
    before = study.state(original)
    out = scatter(original)
    assert study.state(original) == before
    assert out.colnames == ["objectid", "std", "mad_std", "mean", "median", "clipped_std"]
    np.testing.assert_array_equal(out["objectid"], np.arange(128))
    assert all(c.unit == "mag" for c in list(out.itercols())[1:])
    assert all(not out[k].mask.any() for k in out.colnames[1:])
    np.testing.assert_allclose(out["std"], np.sqrt(1 / 24))
    np.testing.assert_allclose(out["mad_std"], 0.25 * 1.482602218505602)
    np.testing.assert_allclose(out["clipped_std"], np.sqrt(1 / 24))
    np.testing.assert_array_equal(out["mean"], 15.25)
    np.testing.assert_array_equal(out["median"], 15.25)


def test_full_fits_comparison_requires_every_batch_and_digest():
    from docs.benchmarks.development273 import verify_fits

    native = verify_fits.read(verify_fits.HERE / "fits.json", "fits_check.py")
    assert study.digest(verify_fits.HERE / "fits.json") == verify_fits.NATIVE_HASH
    # Synthetic match for testing the checker independently of the stock run.
    stock = deepcopy(native)
    for row in stock["batches"]:
        for key in ("sampled", "original", "stock_sample"):
            del row[key]
    assert verify_fits.check(native, stock)["eligible"] == 195600
    for key in ("group", "objects", "kept", "masked", "fits"):
        copy = deepcopy(stock)
        copy["batches"][-1][key] = None
        with pytest.raises(ValueError, match="stock batch"):
            verify_fits.check(native, copy)
    stock["batches"].pop()
    with pytest.raises(ValueError, match="batch count"):
        verify_fits.check(native, stock)


def test_published_job_checksums_and_chart(tmp_path):
    plan, results = report.summarize()
    report.chart(results)
    assert len(results) == len(study.TIERS)
    assert all(x["clocks"]["elapsed_ns"]["decision"] == "inconclusive" for x in results.values())
    assert "\n".join(report.report(plan, results)) + "\n" == (report.HERE / "REPORT.md").read_text()
    changed = shutil.copytree(report.ARCHIVE, tmp_path / "jobs")
    path = changed / "large.jsonl"
    path.write_bytes(path.read_bytes().replace(b'"elapsed_ns":', b'"elapsed_ns":1', 1))
    with pytest.raises(ValueError, match="checksum"):
        report.load_plan(changed, archived=True)
