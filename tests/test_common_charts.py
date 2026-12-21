"""Check the examples and independently reconstruct the charts from individual visits."""

import json
from collections import Counter
from xml.etree import ElementTree as XML

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.table import MaskedColumn, Table

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT
from docs.benchmarks.development377.tasks import CATALOGS
from docs.benchmarks.development377.tasks import HERE as TABLES
from docs.benchmarks.development378.tasks import HERE, PRIMARY, TASKS
from docs.benchmarks.development379.tasks import HERE as SCALARS
from rastropy import _fits_getval, _fits_masks


def first_example(page, after=""):
    markdown = page.read_text()
    if after:
        markdown = markdown.split(after, 1)[1]
    return markdown.split("```python\n", 1)[1].split("```", 1)[0]


@pytest.mark.parametrize("extend", [True, False])
def test_readme_detector_example(tmp_path, extend):
    paths = []
    names = ["NRS1", "NRS2", "NRS2"] * 5
    for i, detector in enumerate(names):
        path = tmp_path / f"jwst{i}.fits"
        hdu = fits.PrimaryHDU()
        if not extend:
            del hdu.header["EXTEND"]
        hdu.header["DETECTOR"] = detector
        hdu.writeto(path)
        paths.append(path)
    ns = {"paths": paths}
    before = fits.getval
    with rt.capture_dispatch() as trace:
        exec(first_example(ROOT / "README.md", "## Common Astropy calls"), ns)
    assert ns["original"] == ns["fast"] == names
    assert fits.getval is before
    if _fits_getval._SUPPORTED and _fits_getval._live():
        route = ("rust", "text") if extend else ("astropy", "outside primary header domain")
        assert trace == {("fits.getval", *route): len(paths)}


def test_guide_coordinate_example():
    ns = {"ra": np.linspace(0, 359.99, 8192) * u.deg, "dec": np.linspace(-90, 90, 8192) * u.deg}
    exec(first_example(HERE / "README.md"), ns)
    assert ns["original"].frame.name == ns["fast"].frame.name == "icrs"
    assert np.all(ns["original"] == ns["fast"])


def timings(folder):
    page = (folder / "compare.html").read_text()
    return json.loads(
        page.split('<script id="timings" type="application/json">')[1].split("</script>")[0]
    )


def check_intervals(folder, page, seed):
    verdicts = Counter()
    for key, row in page["rows"].items():
        visits = json.loads((folder / f"{key}.json").read_text())["samples"]
        n = len(visits)
        assert row["rounds"] == n
        draws = np.random.default_rng(seed).integers(n, size=(10000, n))
        for clock, group in row["clocks"].items():

            def series(arm):
                values = [v["arms"][arm]["wall"] for v in visits]
                return np.array(values if clock in ("call", "wall") else [v[clock] for v in values])

            def interval(a, b):
                r = series(a) / series(b)
                limits = np.quantile(np.median(r[draws], axis=1), (0.025, 0.975))
                return [np.median(r), *limits]

            repeat = {}
            for a in page["names"]:
                for arm in (a, a + "2"):
                    assert group["times"][arm] == np.median(series(arm)) / 1e6
                control = interval(a, a + "2")
                np.testing.assert_allclose(group["checks"][a], control, rtol=1e-14)
                repeat[a] = control[1] >= 0.95 and control[2] <= 1.05
            for pair in page["pairs"]:
                a, b = pair["methods"]
                score = group["scores"][a + "-" + b]
                result = interval(a, b)
                np.testing.assert_allclose(score["paired"], result, rtol=1e-14)
                mid, lo, hi = result
                assert score["stable"] == (repeat[a] and repeat[b])
                assert score["hundred"] == (score["stable"] and lo >= 100)
                if not score["stable"]:
                    decision = "Unstable"
                elif mid > 1.05 and lo > 1:
                    decision = "Faster"
                elif mid < 0.95 and hi < 1:
                    decision = "Slower"
                else:
                    decision = "Inconclusive"
                assert score["decision"] == decision
                verdicts[clock, pair["id"], decision] += 1
    return verdicts


def test_common_intervals_and_decisions():
    page = timings(HERE)
    assert list(page["rows"]) == list(TASKS)
    assert page["views"][0]["keys"] == list(PRIMARY)
    assert check_intervals(HERE, page, 3782026) == {
        ("call", "main", "Faster"): 10,
        ("call", "main", "Slower"): 1,
        ("call", "main", "Unstable"): 1,
    }
    for key, verdict in [("scalar", "Slower"), ("collect", "Unstable")]:
        assert page["rows"][key]["clocks"]["call"]["scores"]["stock-current"]["decision"] == verdict


def check_bars(folder, chart, view, keys, *, methods=("stock", "current")):
    root = XML.parse(folder / (chart + ".svg")).getroot()
    rows = timings(folder)["rows"]
    groups = root.findall("{*}g")
    assert [g.attrib["id"] for g in groups] == list(keys)
    for g, key in zip(groups, keys, strict=True):
        info = rows[key]["clocks"][view]
        times = [info["times"][k] for k in methods]
        score = info["scores"]["-".join(methods)]
        labels = [el.text for el in g.findall("{*}text")]
        assert (f"{score['paired'][0]:.2f}×" if score["stable"] else "—") in labels
        tracks = g.findall("{*}rect[@class='track']")
        assert len(tracks) == 2 and tracks[0].get("width") == tracks[1].get("width")
        for track, method, ms in zip(tracks, methods, times, strict=True):
            (bar,) = g.findall("{*}rect[@class='" + method + "']")
            for axis in ("x", "y", "height"):
                assert bar.get(axis) == track.get(axis)
            expected = float(track.attrib["width"]) * ms / max(times)
            assert float(bar.attrib["width"]) == pytest.approx(expected, abs=5.1e-7)
            text = f"{ms / 1000:.3f} s" if ms >= 1000 else f"{ms:.{3 if ms < 10 else 2}f} ms"
            assert text in [e.text for e in g.findall("{*}text[@class='" + method + "']")]


@pytest.mark.parametrize("size", ["", "-mobile"])
def test_common_bar_lengths_and_labels(size):
    for name, view in zip(
        ("overview", "images", "sky", "units"), timings(HERE)["views"], strict=True
    ):
        check_bars(HERE, name + size, "call", view["keys"])


def test_quantity_modes_and_example():
    page = timings(SCALARS)
    counts = check_intervals(SCALARS, page, 3792026)
    assert sum(counts.values()) == 39
    assert counts["wall", "main", "Faster"] == 5
    assert counts["wall", "main", "Slower"] == 3
    assert counts["wall", "main", "Unstable"] == 4
    assert counts["wall", "main", "Inconclusive"] == 1
    assert not page["rows"]["scalar"]["clocks"]["wall"]["scores"]["stock-current"]["stable"]
    for name in ("elapsed", "elapsed-mobile"):
        check_bars(SCALARS, name, "wall", list(page["rows"]))
    exec(first_example(SCALARS / "README.md"), {})


@pytest.mark.parametrize("n", [4095, 4096, 4097])
def test_mask_examples_on_both_sides_of_row_limit(tmp_path, n):
    path = tmp_path / "sweep.fits"
    flux = np.arange(n, dtype="f4")
    flux[[0, 255, -1]] = np.nan
    Table({"flux": flux, "index": np.arange(n)}).write(path)
    raw = path.read_bytes()
    original = Table.read(path)
    for code in (
        first_example(
            ROOT / "docs/guide/fits.md", "### How fast is reading a catalog with missing values?"
        ),
        first_example(TABLES / "README.md"),
    ):
        ns = {"path": path}
        with rt.capture_dispatch() as calls:
            exec(code, ns)
        table = ns["fast"]
        assert "original" not in ns
        assert type(table) is type(original) is Table
        assert type(table["flux"]) is type(original["flux"]) is MaskedColumn
        np.testing.assert_array_equal(table["flux"].mask, np.isnan(flux))
        np.testing.assert_array_equal(table["flux"].data.data, original["flux"].data.data)
        np.testing.assert_array_equal(table["index"], original["index"])
        assert path.read_bytes() == raw
        if n < 4096 or not _fits_masks.supported():
            assert not calls
        else:
            assert calls == {("fits.table_read", "rust", "numeric masks"): 1}


def test_both_catalog_clocks_and_all_three_pairs():
    page = timings(TABLES)
    assert list(page["rows"]) == sorted(CATALOGS, key=lambda k: -CATALOGS[k].rows)
    assert [view["clock"] for view in page["views"]] == ["read", "map"]
    for view in page["views"]:
        assert view["keys"] == list(page["rows"])
    counts = check_intervals(TABLES, page, 3772026)
    assert sum(counts.values()) == 48
    for clock in ("read", "map"):
        assert counts[clock, "main", "Faster"] == 5
        assert counts[clock, "main", "Inconclusive"] == 3
        assert counts[clock, "prior", "Faster"] == 1
        assert counts[clock, "change", "Faster"] == 5


@pytest.mark.parametrize("size", ["", "-mobile"])
def test_catalog_bar_lengths_and_labels(size):
    keys = timings(TABLES)["rows"]
    for clock in ("read", "map"):
        check_bars(TABLES, clock + size, clock, keys)
    check_bars(TABLES, "change" + size, "read", keys, methods=("prior", "current"))
