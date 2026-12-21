"""Measurement checks for the README and local charts, independent of machine speed."""

import json
import re
from collections import Counter
from copy import deepcopy
from html import unescape
from itertools import permutations
from xml.etree import ElementTree

import numpy as np
import pytest

from examples.benchmark_methods import ARMS, comparison, schedule, visit
from examples.compare_methods import Example
from scripts.benchmark_charts import chart, overview, summarize, surveys, verify_method
from scripts.compare_benchmarks import OUTPUT, REPORTS, item, quick_compare, render, saved


def test_quick_comparisons():
    page = quick_compare()
    assert OUTPUT.with_name("quick-compare.html").read_text() == page
    assert "<script src=" not in page and "<link " not in page
    groups = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert [g["name"] for g in groups] == ["TESS", "Kepler", "NANOGrav", "SDSS"]
    for g in groups:
        compile(g["code"], "<quick comparison>", "exec")
        original, scope, fast = g["code"].splitlines()
        assert original.partition(" = ")[2] == fast.partition(" = ")[2]
        method, job = g["rows"]
        assert method["scope"] == job["scope"] and method["scope"] in scope
        for row in g["rows"]:
            assert row["stable"] and row["low"] > 1
            assert row["stock"] > row["scoped"] > 0
            assert row["low"] <= row["ratio"] <= row["high"]


def test_readme_inventory_matches_the_classification_of_each_entry():
    from checks.workflow_notes import check_inventory

    check_inventory()


def test_portable_comparisons():
    page = render()
    assert page == OUTPUT.read_text()
    assert "<script src=" not in page and "<link " not in page
    assert page.count("<details>") == 514
    assert page.count('<strong data-saved="') == 514 - page.count("<strong>—</strong>")
    assert page.count('data-saved="Time saved"') == 13
    assert '<label for="query">Search all benchmarks</label>' in page
    for pane, count in (
        ("common", 12),
        ("methods", 178),
        ("files", 85),
        ("projects", 10),
        ("fits", 45),
        ("catalogs", 81),
        ("bootstrap", 12),
        ("scatter", 25),
        ("positions", 7),
        ("solar", 15),
        ("arithmetic", 13),
        ("ccd", 10),
        ("display", 21),
    ):
        assert page.count(f'aria-controls="{pane}"') == 1
        panel = page.split(f'<div id="{pane}">', 1)[1].split("<footer>", 1)[0]
        assert panel.count("<summary>") == count
    all_examples = re.findall(r"<code>(.*?)</code>", page, re.S)
    assert len(all_examples) == 414
    common = [unescape(e) for e in all_examples if "(*next(inputs))" in e]
    assert len(common) == page.count(f"{REPORTS}/development378/REPORT.md") == 12
    from docs.benchmarks.development378.snippets import scopes
    from docs.benchmarks.development378.tasks import CASES

    for (key, case), snippet in zip(CASES.items(), common, strict=True):
        compile(snippet, "<common call>", "exec")
        call = case.function + "(*next(inputs))"
        context = ", ".join("rastropy." + s for s in scopes(key))
        assert snippet == f"original = {call}\nwith {context}:\n    accelerated = {call}"
    from docs.benchmarks.development377.charts import ORDER
    from docs.benchmarks.development377.snippets import example as mask_example
    from docs.benchmarks.development377.snippets import setup

    mask_scope = "accelerate_fits_tables(masks=True)"
    masked = [unescape(e) for e in all_examples if mask_scope in e]
    assert len(masked) == page.count(f"{REPORTS}/development377/REPORT.md") == 16
    for j, clock in enumerate(("read", "map")):
        for key, snippet in zip(ORDER, masked[j * 8 : j * 8 + 8], strict=True):
            compile(snippet, "<masked read>", "exec")
            assert f"{setup(clock)}\n\n{snippet}" == mask_example(key, clock)
            assert snippet.count("Table.read(") == 2
            assert snippet.count("\ncount = write_map(") == 2 * (clock == "map")
            assert "del original\n\nwith rastropy." in snippet
    examples = [e for e in all_examples if "(*next(inputs))" not in e and mask_scope not in e]
    assert len(examples) == 386
    assert page.count(f"{REPORTS}/development376/REPORT.md") == 16
    unsigned = [unescape(e) for e in examples if "accelerate_fits_getdata(unsigned=True)" in e]
    assert len(unsigned) == 16
    for expr, count in (
        ("[fits.getdata(p) for p in paths]", 4),
        ("[fits.getdata(p, memmap=False)", 3),
        ("fits.getdata(p, header=True)", 1),
        ("fits.getdata(p, ext=3)", 1),
        ("fits.getdata(p, ext=3, memmap=False)", 1),
        ("fits.getdata(p, ext=3, header=True)", 1),
        ("quality_counts(paths)", 1),
        ("add_frames(paths, next(outputs))", 1),
        ("levels(paths)", 1),
        ("mean_bias(paths, next(outputs))", 1),
        ("planes(paths, (1, 2, 3, 4, 5), separate=True)", 1),
    ):
        assert sum(e.count(expr) == 2 for e in unsigned) == count
    assert page.count(f"{REPORTS}/development375/REPORT.md") == 18
    cuts = [unescape(e) for e in examples if "ZScaleInterval(" in e]
    sheets = [unescape(e) for e in examples if "sheet(paths, next(outputs)" in e]
    assert (len(cuts), len(sheets)) == (12, 6)
    assert all("rastropy.accelerate_image_limits():" in e for e in [*cuts, *sheets])
    assert all("with rastropy.accelerate_fits()," in e for e in sheets)
    assert sum(e.count("per_frame=True") == 2 for e in sheets) == 2
    assert sum(e.count("for frame in cube") == 2 for e in cuts) == 2
    for arg in ("0.1", "0.2", "0.4"):
        assert sum(e.count("contrast=" + arg) == 2 for e in cuts) == 1
    assert page.count(f"{REPORTS}/development374/REPORT.md") == 15
    opened = [unescape(e) for e in examples if "accelerate_fits_open(" in e]
    assert len(opened) == 15
    for expr, count in (
        ("planes(paths, (0,))", 2),
        ("planes(paths, (1,))", 3),
        ("planes(paths, (1,), headers=True)", 2),
        ("planes(paths, (1,), copy=True)", 1),
        ("planes(paths, (1, 4))", 1),
        ("planes(paths, (1, 2))", 1),
        ("planes(paths, (1, 2, 3, 4, 5))", 1),
        ("planes(paths, (1, 2, 3, 4, 5, 6))", 1),
        ("flag_counts(paths)", 1),
        ("crop_cube(paths, next(outputs))", 1),
        ("sum_frames(paths, next(outputs))", 1),
    ):
        assert sum(e.count(expr) == 2 for e in opened) == count
    assert page.count(f"{REPORTS}/development373/REPORT.md") == 15
    images = [unescape(e) for e in examples if "accelerate_fits_getdata()" in e]
    assert len(images) == 15
    for expr, count in (
        ("fits.getdata(path)", 5),
        ("fits.getdata(path, ext=1)", 3),
        ("fits.getdata(path, ext=1, header=True)", 2),
        ("fits.getdata(path, ext=1, memmap=False)", 1),
        ("science_chips(paths[0])", 1),
        ("flag_counts(paths)", 1),
        ("crop_cube(paths, next(outputs))", 1),
        ("add_frames(paths, next(outputs))", 1),
    ):
        assert sum(e.count(expr) == 2 for e in images) == count
    assert page.count(f"{REPORTS}/development372/REPORT.md") == 13
    summaries = [unescape(e) for e in examples if "accelerate_fits_info(" in e]
    assert len(summaries) == 13
    for expr, count in (
        ("display(paths)", 6),
        ("summaries(paths)", 6),
        ("save_report(paths, next(outputs))", 1),
    ):
        assert sum(e.count(expr) == 2 for e in summaries) == count
    assert page.count(f"{REPORTS}/development370/REPORT.md") == 6
    metadata = [unescape(e) for e in examples if "accelerate_fits_getheader(" in e]
    assert len(metadata) == 6
    for expr, count in (
        ("header_pairs(paths)", 4),
        ("cos_inventory(paths)", 1),
        ("catalog_schemas(paths)", 1),
    ):
        assert sum(e.count(expr) == 2 for e in metadata) == count
    assert page.count(f"{REPORTS}/development369/REPORT.md") == 6
    keywords = [unescape(e) for e in examples if "accelerate_fits_getval(" in e]
    assert len(keywords) == 6
    assert sum("assume_immutable=True" in e for e in keywords) == 3
    for expr in ('fits.getval(p, "DETECTOR")', "select(paths)", "groups(paths)"):
        assert sum(e.count(expr) == 2 for e in keywords) == 2
    assert page.count(f"{REPORTS}/development367/REPORT.md") == 16
    records = [unescape(e) for e in examples if "accelerate_table_records()" in e]
    assert len(records) == 8 and all("accelerate_fits_text()" in e for e in records)
    for expr in ("Table(next(records))", "load(path)"):
        assert sum(e.count(expr) == 2 for e in records) == 4
    assert page.count(f"{REPORTS}/development366/REPORT.md") == 25
    distances = [unescape(e) for e in examples if "accelerate_curved_distances()" in e]
    assert len(distances) == 25
    for expr in (
        "next(models).lookback_time(z)",
        "next(models).comoving_distance(z)",
        "next(models).absorption_distance(z)",
        "distances(next(models), z)",
        "attach(path, next(outputs), **options)",
    ):
        assert sum(e.count(expr) == 2 for e in distances) == 5
    assert page.count("324,424 spectra") == 10
    assert page.count(f"{REPORTS}/development365/REPORT.md") == 16
    motion = [unescape(e) for e in examples if "accelerate_space_motion()" in e]
    assert len(motion) == 16
    for expr in (
        "next(frames).apply_space_motion(new_obstime=target)",
        "stars.data.represent_as(*pair)",
        "correct(ra, dec, pmra, pmdec, start, target)",
        "advance(path, next(outputs), correct=correct)",
    ):
        assert sum(e.count(expr) == 2 for e in motion) == 4
    assert page.count(f"{REPORTS}/development364/REPORT.md") == 8
    retained = [unescape(e) for e in examples if "accelerate_fits_close()" in e]
    assert len(retained) == 16
    for expr in ("next(files).close()", "keep(path)"):
        assert sum(e.count(expr) == 2 for e in retained) == 4
    assert sum(e.count("next(opened).close()") == 2 for e in retained) == 4
    assert (
        sum(
            e.count("track(paths, next(outputs))") == 2 and "accelerate_geodetic()" in e
            for e in retained
        )
        == 4
    )
    assert page.count("columns.append(hdu.columns)") == 4
    assert page.count(f"{REPORTS}/development363/REPORT.md") == 12
    positions = [unescape(e) for e in examples if "accelerate_geodetic()" in e]
    assert len(positions) == 16
    assert sum(e.count("EarthLocation.from_geodetic(") == 2 for e in positions) == 6
    assert sum(e.count("SiteRegistry.from_json(records)") == 2 for e in positions) == 1
    assert sum(e.count("track(paths, next(outputs))") == 2 for e in positions) == 8
    assert sum(e.count("positions(source, next(outputs))") == 2 for e in positions) == 1
    assert page.count(f"{REPORTS}/development362/REPORT.md") == 12
    stacked = [unescape(e) for e in examples if "accelerate_hstack()" in e]
    assert len(stacked) == 12
    assert sum(e.count('hstack(tables, join_type="exact"') == 2 for e in stacked) == 6
    for flag in ("True", "False"):
        jobs = [e for e in stacked if e.count(f"project={flag}") == 2]
        assert len(jobs) == 3
        assert all(e.count("next(outputs)") == 2 for e in jobs)
    assert page.count(f"{REPORTS}/development361/REPORT.md") == 9
    lists = [unescape(e) for e in examples if "accelerate_angle_lists()" in e]
    assert len(lists) == 6
    assert sum('SkyCoord(ra, dec, unit="deg", frame="icrs")' in e for e in lists) == 3
    assert sum('QTable({"objectid": ids, "radius": measurements})' in e for e in lists) == 3
    assert page.count("Stock Astropy with arrays took ") == 9
    assert page.count(f"{REPORTS}/development360/REPORT.md") == 15
    pixels = [e for e in examples if "accelerate_wcs_axes()" in e]
    assert len(pixels) == 12
    assert sum("utils.proj_plane_pixel_scales(w.celestial)" in e for e in pixels) == 2
    assert sum("find_optimal_celestial_wcs(prepared)" in e for e in pixels) == 1
    assert page.count("DR9 BASS · ") == 3
    assert page.count("The earlier copy scope took ") == 12
    assert page.count(f"{REPORTS}/development359/REPORT.md") == 12
    assert sum("accelerate_jackknife()" in e for e in examples) == 9
    assert page.count(f"{REPORTS}/development355/REPORT.md") == 6
    assert sum("accelerate_transit_search(workers=1)" in e for e in examples) == 6
    assert sum(e.count("search(curves)") == 2 for e in examples) == 6
    (legend,) = [e for e in examples if "ax.get_legend()" in e]
    assert legend.count("ax.get_legend().get_window_extent()") == 2
    assert page.count(f"{REPORTS}/development353/REPORT.md") == 10
    assert page.count(f"{REPORTS}/development354/REPORT.md") == 10
    assert sum("accelerate_plot_legends()" in e for e in examples) == 7
    assert sum("accelerate_image_rendering()" in e for e in examples) == 6
    assert sum("cmap(intensity, bytes=True)" in e for e in examples) == 3
    assert sum("accelerate_image_rendering(fused=True)" in e for e in examples) == 3
    assert sum(e.count("colorizer.to_rgba(image)") == 2 for e in examples) == 3
    (mosaic,) = [e for e in examples if "bounded_roundtrip=True" in e]
    assert mosaic.count("reproject_interp((image, detector), target, shape_out=shape)") == 2
    assert "accelerate_wcs_headers(), rastropy.accelerate_pixel_mappings(" in mosaic
    assert page.count(f"{REPORTS}/development356/REPORT.md") == 4
    lookups = [e for e in examples if "table.loc[names]" in e or "table.loc[ids]" in e]
    assert len(lookups) == 19
    for example in lookups:
        assert "accelerate_index_lookup(), rastropy.accelerate_indexed_slicing()" in example
    assert page.count('class="scope">accelerate_indexed_slicing(records=False)') == 15
    assert page.count('class="scope">accelerate_indexed_slicing()') == 41
    assert sum("table[positions]" in call for call in examples) == 6
    assert sum("accelerate_indexed_slicing(records=False)" in e for e in examples) == 3
    assert sum("table.loc_indices[names]" in call for call in examples) == 6
    assert sum("accelerate_table_rows()" in call for call in examples) == 9
    assert sum("accelerate_wcs_copies()" in call for call in examples) == 7
    assert sum("accelerate_gammapy_regions(maps=True)" in call for call in examples) == 4
    assert sum("m.copy() for m in systems" in call for call in examples) == 3
    assert page.count(f"{REPORTS}/development341/REPORT.md") == 3
    assert page.count(f"{REPORTS}/development344/REPORT.md") == 3
    assert page.count(f"{REPORTS}/development351/REPORT.md") == 4
    fits = [e for e in examples if "minuit_batch=True" in e]
    assert len(fits) == 3
    for e in fits:
        assert e.count("fit.optimize(datasets=spectra)") == 2
        assert "accelerate_gammapy_covariance(shared_model=True)" in e
    assert page.count(f"{REPORTS}/development342/REPORT.md") == 6
    assert page.count(f"{REPORTS}/development343/REPORT.md") == 6
    assert sum("accelerate_quantities()" in call for call in examples) == 6
    assert sum("list(degrees)" in call for call in examples) == 3
    assert page.count("Galactic catalog · collection only") == 3
    assert page.count("Galactic catalog · iteration and collection") == 3
    assert sum("ccdproc.cosmicray_lacosmic(" in call for call in examples) == 6
    assert sum("fused_lacosmic=True" in call for call in examples) == 3
    assert sum("accelerate_angle_parsing()" in call for call in examples) == 3
    assert sum("accelerate_tables(aggregate=True)" in call for call in examples) == 9
    for name in ("nanmin", "nanmax"):
        assert sum(f"groups.aggregate(np.{name})" in call for call in examples) == 3
    assert sum("aggregate_downsample(" in call for call in examples) == 4
    assert sum("accelerate_geometry()" in call for call in examples) == 12
    assert sum("stats.bootstrap(" in call for call in examples) == 9
    for example in examples:
        source = unescape(example)
        compile(source, "<chart>", "exec")
        original, scope, accelerated = source.splitlines()
        assert original.startswith("original = ")
        assert scope.startswith("with rastropy.")
        assert original.partition(" = ")[2] == accelerated.partition(" = ")[2]
    reports = re.findall(r'href="([^"]+)"', page)
    assert sum("accelerate_fits_cards()" in call for call in examples) == 5
    assert sum("accelerate_fits_header_copies()" in call for call in examples) == 18
    edited = [x for x in examples if "accelerate_fits_header_edits()" in x]
    assert len(edited) == 9
    assert reports.count(f"{REPORTS}/development357/REPORT.md") == 9
    for expr in (
        "next(headers).strip()",
        "fits.PrimaryHDU(image, header=template)",
        "write_maps(path, next(outputs))",
    ):
        assert sum(e.count(expr) == 2 for e in edited) == 3
    assert reports.count(f"{REPORTS}/development358/REPORT.md") == 4
    assert page.count("SDSS · Python launch to exit") == 4
    assert page.count('<pre class="fast">python -m rastropy --scope ') == 4
    assert len(reports) == page.count("<details>")
    assert reports.count(f"{REPORTS}/development350/REPORT.md") == 12
    assert page.count("SDSS DR7 · name index ·") == 12
    assert sum("next(tables).add_index(" in e for e in examples) == 4
    assert sum("accelerate_column_sort()" in e for e in examples) == 4
    assert reports.count(f"{REPORTS}/development348/REPORT.md") == 12
    assert page.count("SDSS DR7 · direct loc ·") == 12
    assert reports.count(f"{REPORTS}/development348/ORDER-RESULTS.md") == 9
    assert reports.count(f"{REPORTS}/development347/REPORT.md") == 9
    assert page.count("SDSS DR7 · packed rows ·") == 9
    assert reports.count(f"{REPORTS}/development346/REPORT.md") == 7
    assert sum("accelerate_fits_tables()" in e for e in examples) == 15
    assert sum("Table.read(path)" in e for e in examples) == 7
    assert page.count("· table I/O ·") == 15
    assert reports.count(f"{REPORTS}/development349/REPORT.md") == 12
    assert reports.count(f"{REPORTS}/development349/SURVEY-RESULTS.md") == 3
    assert reports.count(f"{REPORTS}/development345/REPORT.md") == 9
    assert page.count("SDSS DR7 · grouped names ·") == 9
    assert sum("accelerate_index_lookup(dense_names=False)" in e for e in examples) == 3
    assert reports.count(f"{REPORTS}/development339/REPORT.md") == 5
    assert reports.count(f"{REPORTS}/development340/REPORT.md") == 9
    assert reports.count(f"{REPORTS}/development336/REPORT.md") == 9
    assert reports.count(f"{REPORTS}/development335/REPORT.md") == 9
    assert reports.count(f"{REPORTS}/development334/RESULTS.md") == 12
    assert page.count("The previous Rastropy build took") == 6
    assert page.count("73,277 at |b| ≥ 45°") == 1
    assert reports.count(f"{REPORTS}/development329/REPORT.md") == 9
    assert reports.count(f"{REPORTS}/development324/REPORT.md") == 7
    assert reports.count(f"{REPORTS}/development325/REPORT.md") == 6
    assert reports.count(f"{REPORTS}/development328/REPORT.md") == 14
    assert page.count("Prior CCD mode took") == 14
    assert sum("ccd_arithmetic=True" in call for call in examples) == 12
    assert reports.count(f"{REPORTS}/development331/REPORT.md") == 4
    assert page.count("Earlier fused Rust took") == 4
    for url in reports:
        assert url.startswith(REPORTS + "/")
        assert (OUTPUT.parent / "benchmarks" / url[len(REPORTS) + 1 :]).is_file()
    assert "Astropy sort" in page and "Corrected" in page and "Partial" in page


def test_time_saved_uses_the_paired_ratio_and_preserves_notes():
    metrics = dict(stock=20, scoped=6, stable=True, ratio=4, low=2, high=5)
    html = item("sample", "demo", metrics, "", 320)
    assert '<strong data-saved="75.0%">4.00×</strong>' in html
    assert 'data-saved="50.0% to 80.0%"' in html
    metrics["note"] = "Partial"
    assert "<small>Partial</small>" in item("sample", "demo", metrics, "", 320)
    assert saved(1.0) == saved(0.99999) == "0.0%"
    assert saved(0.8) == "-25.0%"
    assert saved(10000) == ">99.9%"


def test_portable_comparison_rejects_unstable_control():
    with pytest.raises(ValueError, match="unstable"):
        item("case", "size", {"stable": False}, "", 0)
    with pytest.raises(ValueError, match="unstable"):
        item("case", "size", {"stable": False, "ratio": 22.0}, "", 0)


def test_bootstrap_chart_keeps_times_and_withholds_unstable_speedup():
    from scripts.bootstrap_charts import measurements

    m = measurements("medium")["median"]
    assert m["stable"] is False and m["ratio"] is None
    html = item("median", m["detail"], m, "example", 319)
    assert "Noisy repeat" in html and "Paired speedup" not in html
    assert "<strong>—</strong>" in html
    assert "data-saved" not in html
    assert all(f"{m[k]:.3f} ms" in html for k in ("stock", "scoped"))


def test_noisy_position_control_keeps_raw_times_without_speedups(monkeypatch):
    from scripts import position_charts as positions
    from scripts.compare_benchmarks import position_rows

    original = positions.read

    def slow_repeat(tier, study):
        doc = original(tier, study)
        for sample in doc["records"][1:]:
            arms = sample["arms"]
            for arm in ("control", "stock"):
                clocks = arms[arm]
                ns = [200 if arm == "control" else 100] * 2
                if tier == "sdss":
                    clocks["clocks"] = ns
                else:
                    clocks["ns"] = dict.fromkeys(positions.STAGES, ns)
        return doc

    monkeypatch.setattr(positions, "read", slow_repeat)
    for row in position_rows():
        assert "Noisy repeat" in row and "Speedup withheld" in row
        assert "Previous / current" not in row and "data-saved" not in row
        assert " ms" in row


@pytest.mark.parametrize(
    "case,fused", [("clean", False), ("filter7", False), ("clean", True), ("reduction", True)]
)
def test_detector_chart_requires_routes_batches_and_controls(case, fused):
    from scripts.ccd_charts import FUSED, HERE, measure

    root = FUSED if fused else HERE
    name = "guide" if case == "reduction" else "medium"
    doc = json.loads((root / f"{name}.json").read_bytes())
    result = measure(doc, case, fused=fused)
    assert result["stable"] and result["scope"] == "accelerate_ccdproc"
    for sample in doc["samples"]:
        for key in ("stock", "control"):
            for entry in sample["arms"][key][case]:
                entry["wall"] = 100 if key == "stock" else 200
    result = measure(doc, case, fused=fused)
    assert result["ratio"] is None and result["note"] == "Noisy repeat"
    batch = doc["samples"][0]["arms"]["current"][case]
    batch[-1]["route"] = 0
    with pytest.raises(ValueError, match="dispatch"):
        measure(doc, case, fused=fused)
    batch.pop()
    with pytest.raises(ValueError, match="batch"):
        measure(doc, case, fused=fused)


def record():
    clocks = {"stock": 200, "scoped": 100, "repeat": 200}
    return {
        "case": "julian_dates",
        "scope": "accelerate_time_scales",
        "warmup_calls": {"time.output|rust|jd.text": 1},
        "rounds_ns": [{arm: [clocks[arm]] for arm in order} for order in schedule()],
    }


def test_local_comparison_and_uncertainty():
    r = record()
    assert Counter(map(tuple, r["rounds_ns"])) == {order: 4 for order in permutations(ARMS)}
    m = comparison(r)
    assert m["native"] and m["ratio"] == 2 and m["low"] == m["high"] == 2
    for mobile in (False, True):
        svg = chart("Local", [("Time(…)", "Dates", m)], mobile)
        root = ElementTree.fromstring(svg)
        assert {"accelerate_time_scales()", "Astropy", "Rastropy", "2.00×"} <= set(root.itertext())
    r["warmup_calls"] = {}
    assert not comparison(r)["native"]
    for row in r["rounds_ns"]:
        row["repeat"] = [150]
    m = comparison(r)
    assert m["ratio"] is None and m["note"] == "Noisy repeat"


def test_pair_before_taking_median():
    stock = np.array([100, 300, 1000])
    scoped = np.array([1, 200, 100])
    assert summarize(stock, scoped, stock, 10)["ratio"] == 10


@pytest.mark.parametrize("problem", ["order", "batch", "clock"])
def test_reject_incomplete_local_timings(problem):
    r = record()
    if problem == "order":
        r["rounds_ns"].pop()
    elif problem == "batch":
        for row in r["rounds_ns"]:
            for key in row:
                row[key] *= 2
    else:
        r["rounds_ns"][0]["stock"] = [0]
    with pytest.raises(ValueError):
        comparison(r)


def test_validate_each_visit_after_scope_exit():
    from contextlib import contextmanager

    events = []

    @contextmanager
    def scope():
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    def observe(result):
        events.append("observe")
        return result

    example = Example(scope, lambda: np.array([-0.0]), observe, "")
    with pytest.raises(AssertionError, match="Different output bytes"):
        visit(example, np.array([0.0]), "scoped")
    assert events == ["enter", "exit", "observe"]


@pytest.mark.parametrize(
    "field,value", [("calls", {}), ("observed", "different"), ("restored", False)]
)
def test_archive_rejects_wrong_dispatch_output_or_state(field, value):
    calls = {"wcs.init|rust|SIP": 20}
    sample = {
        k: dict(calls={}, observed="same", restored=True) for k in ("stock", "control", "current")
    }
    trace = deepcopy(sample)
    trace["current"]["calls"] = calls
    verify_method(trace, [sample], "observed", calls)
    target = trace if field == "calls" else sample
    target["current"][field] = value
    with pytest.raises(ValueError):
        verify_method(trace, [sample], "observed", calls)


@pytest.mark.parametrize("case", ["reduction", "multiply", "subtract", "copy", "calibrate"])
def test_ccd_arithmetic_compares_the_same_call_across_revisions(case):
    from scripts.ccd_charts import TILED, measure

    tier = "guide" if case == "reduction" else "super"
    doc = json.loads((TILED / f"{tier}.json").read_bytes())

    def row():
        return measure(doc, case, arithmetic=True, tiled=True)

    result = row()
    assert result["rounds"] == (40 if tier == "guide" else 10)
    assert result["arguments"] == "ccd_arithmetic=True"
    assert result["baseline"] > 0 and result["previous"] > 0
    for trial in doc["samples"]:
        for arm, value in dict(
            stock=600, control=600, previous=300, baseline=150, current=100
        ).items():
            for sample in trial["arms"][arm][case]:
                sample["wall"] = value
    result = row()
    assert result["ratio"] == 6 and result["change"] == (1.5, 1.5, 1.5)
    for trial in doc["samples"]:
        for sample in trial["arms"]["control"][case]:
            sample["wall"] = 300
    bad = row()
    assert not bad["stable"] and bad["ratio"] is None and "change" not in bad
    batch = doc["samples"][0]["arms"]["baseline"][case]
    batch[-1]["route"] = None
    with pytest.raises(ValueError, match="dispatch"):
        row()
    batch.pop()
    with pytest.raises(ValueError, match="batch"):
        row()


@pytest.mark.parametrize("mobile", [False, True])
def test_survey_axis_uses_paired_ratios(mobile):
    pairs = list(surveys())
    root = ElementTree.fromstring(overview(pairs, mobile))
    ticks = root.findall("{*}text")[1:]
    assert [t.text for t in ticks] == ["1×", "10×", "100×", "1,000×"]
    start, step, *_ = np.diff([0, *[int(t.get("x")) for t in ticks]])
    for group, (*_, method, job) in zip(root.findall("{*}g"), pairs, strict=True):
        x_call = float(group.find("{*}circle").get("cx"))
        square = group.findall("{*}rect")[-1]
        x_job = float(square.get("x")) + float(square.get("width")) / 2
        for x, measurement in [(x_call, method), (x_job, job)]:
            assert x == pytest.approx(start + step * np.log10(measurement["ratio"]), abs=0.006)
            assert f"{measurement['ratio']:.2f}×" in group.itertext()
    pairs[0][-1]["ratio"] = 1001
    with pytest.raises(ValueError, match="axis"):
        overview(pairs, mobile)


def test_ztf_range_separates_clocks_and_withholds_noisy_comparisons(monkeypatch):
    from scripts import range_charts

    raw = range_charts.read("medium")
    monkeypatch.setattr(range_charts, "read", lambda _: raw)
    samples = raw["records"][1:]
    for row in samples:
        for role, ns in [("stock", 800), ("current", 100), ("control", 800)]:
            row["arms"][role]["ns"]["maximum"][0] = ns
        row["arms"]["control"]["ns"]["minimum"][0] = 10
    minimum = range_charts.measurement("medium", "minimum")
    maximum = range_charts.measurement("medium", "maximum")
    assert minimum["ratio"] is None and minimum["note"] == "Noisy repeat"
    assert maximum["ratio"] == maximum["low"] == maximum["high"] == 8
    assert maximum["call"] == "grouped.groups.aggregate(np.nanmax)"
    samples[-1]["arms"]["stock"]["ns"]["total"][0] = 0
    with pytest.raises(ValueError, match="Invalid timing"):
        range_charts.measurement("medium", "total")
    raw["records"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        range_charts.measurement("medium", "minimum")


def test_range_panel_pairs_tasks_for_the_same_sources():
    from scripts.compare_benchmarks import range_compare

    page = range_compare()
    assert page == (OUTPUT.parent / "benchmarks/development329/compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    groups = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert [g["name"] for g in groups] == [
        "331,689 visits",
        "2,014,776 visits",
        "15,944,659 visits",
    ]
    for group in groups:
        compile(group["code"], "<ZTF>", "exec")
        lo, hi, total = group["rows"]
        assert lo["input"] == hi["input"] == total["input"]
        assert lo["call"] in group["code"] and hi["call"] in group["code"]
        assert all(total[k] > lo[k] + hi[k] for k in ("stock", "scoped"))
        assert all(row["stable"] == (row["ratio"] is not None) for row in group["rows"])


def test_solar_grid_comparison_uses_the_measured_stage_clocks():
    from scripts import solar_charts as solar
    from scripts.compare_benchmarks import solar_compare

    page = solar_compare()
    groups = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert [g["name"] for g in groups] == ["SunPy", "1,024²", "2,048²", "4,096²"]
    assert [len(g["rows"]) for g in groups] == [1, 5, 5, 5]
    raw = json.loads((solar.HERE / "measurements.json").read_bytes())
    assert len(raw["rounds"]) == 9
    for group, tier in zip(groups, ("gallery", *solar.TIERS), strict=True):
        compile(group["code"], "<solar comparison>", "exec")
        names = [tier]
        if tier != "gallery":
            names += [f"{tier}_{k}" for k in solar.STAGES]
            assert all(row["label"] in group["code"] for row in group["rows"][1:])
            assert [row["backend"] for row in group["rows"][1:]] == [
                "rust",
                "astropy",
                "rust",
                "rust",
            ]
            assert group["rows"][2]["input"].endswith(" · Astropy")
        for name, row in zip(names, group["rows"], strict=True):

            def times(arm):
                return np.array(
                    [r["entries"][arm]["series"][name]["wall_ns"] for r in raw["rounds"][1:]]
                )

            stock, current = times("stock"), times("current")
            assert row["stock"] == np.median(stock) / 1e6
            assert row["scoped"] == np.median(current) / 1e6
            assert row["previous"] == np.median(times("previous")) / 1e6
            assert row["repeat"][0] == np.median(stock / times("control"))
            assert row["stable"] == (0.95 <= row["repeat"][1] <= row["repeat"][2] <= 1.05)
            assert row["ratio"] == (np.median(stock / current) if row["stable"] else None)


def test_solar_comparison_rejects_a_changed_archive(tmp_path, monkeypatch):
    from scripts import solar_charts as solar

    (tmp_path / "measurements.json").write_bytes(
        (solar.HERE / "measurements.json").read_bytes() + b" "
    )
    (tmp_path / "pins.json").write_bytes((solar.HERE / "pins.json").read_bytes())
    monkeypatch.setattr(solar, "HERE", tmp_path)
    with pytest.raises(ValueError, match="Changed solar observations"):
        solar.measure()


def test_readme_pairs_the_original_method_with_verified_rust_work_or_fallback():
    from scripts.benchmark_charts import METHOD_SCOPES, METHOD_WORK, METHODS, ROOT, measurements

    assert METHOD_WORK.keys() == METHOD_SCOPES.keys()
    for suffix in ("", "-mobile"):
        chart = ElementTree.parse(ROOT / f"assets/method-timings{suffix}.svg")
        groups = chart.findall("{*}g")
        for group, (call, _, study, case) in zip(groups, METHODS, strict=True):
            label, dispatch = METHOD_SCOPES[study, case]
            values = measurements(study, case, scopes=METHOD_SCOPES)
            text = [node.text for node in group.findall("{*}text")]
            assert call in text and f"{label}()" in text
            caption = METHOD_WORK[study, case]
            assert caption in text and caption.startswith("Rust " if dispatch else "Astropy ")
            assert all("|rust|" in k for k in dispatch)
            for arm, name in (("stock", "Astropy"), ("scoped", "Rastropy")):
                assert text[text.index(name) + 1] == f"{values[arm]:,.3f} ms"
            assert f"{values['ratio']:.2f}×" in text


@pytest.mark.parametrize("tier", ["medium", "large", "super", "guide"])
def test_detector_chart_checks_three_references_and_matches_the_interactive_panel(tier):
    from scripts.ccd_charts import REGIONS, measure

    html = (REGIONS / "compare.html").read_text()
    panel = json.loads(html.split("const data = ", 1)[1].split(";\n", 1)[0])[tier]
    assert "<script src=" not in html and "<link " not in html
    raw = json.loads((REGIONS / f"{tier}.json").read_bytes())
    case = "reduction" if tier == "guide" else "clean"
    result = measure(raw, case, fused=True, tiled=True)

    def times(arm):
        return np.array(
            [np.mean([x["wall"] for x in row["arms"][arm][case]]) for row in raw["samples"]]
        )

    current = times("current")
    assert result["stable"] == panel["stable"]
    assert result["rounds"] == panel["rounds"]
    for arm in ("stock", "previous", "baseline", "current"):
        m = np.median(times(arm))
        assert m / 1e9 == panel["seconds"][arm]
        assert m / 1e6 == result["scoped" if arm == "current" else arm]
    if result["stable"]:
        comparisons = [
            (result["ratio"], result["low"], result["high"]),
            result["change"],
            result["revision"],
        ]
        for i, name in enumerate(("stock", "previous", "baseline")):
            assert comparisons[i][0] == np.median(times(name) / current)
            assert comparisons[i] == tuple(panel["pairs"][i][k] for k in ("ratio", "low", "high"))
    else:
        assert result["ratio"] is None and "revision" not in result
    for row in raw["samples"]:
        for x in row["arms"]["control"][case]:
            x["wall"] = 1
    assert measure(raw, case, fused=True, tiled=True)["ratio"] is None
    raw["samples"][0]["arms"]["baseline"][case][0]["route"] = []
    with pytest.raises(ValueError, match="dispatch"):
        measure(raw, case, fused=True, tiled=True)


def test_flux_chart_uses_paired_timings_and_withholds_unstable_comparisons():
    folder = OUTPUT.parent / "benchmarks" / "development332"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = json.loads(
        page.split('<script id="measurements" type="application/json">', 1)[1].split(
            "</script>", 1
        )[0]
    )
    assert len(data) == 4
    clocks = []
    for i in range(8):
        rows = json.loads((folder / f"slot{i}.json").read_text())["results"]
        visits = {r["role"]: r["times"] for r in rows if r["phase"] == "timed"}
        clocks.append(
            [[pair[0] for pair in visits[k]] for k in ("stock", "control", "previous", "current")]
        )
    clocks = np.array(clocks)
    assert clocks.shape == (8, 4, 109)
    for row, index in zip(data, [slice(None), [102, 107], [102], [107]], strict=True):
        times = clocks[:, :, index].sum(axis=2)
        assert row["times"] == list(np.median(times, axis=0) / 1e9)
        for key, base, den in (("stock", 0, 3), ("extra", 2, 3), ("control", 0, 1)):
            assert row[key][0] == np.median(times[:, base] / times[:, den])
        assert row["stable"] == (row["control"][1] >= 0.95 and row["control"][2] <= 1.05)
    for name in ("tutorial", "tutorial-mobile"):
        image = ElementTree.parse(folder / (name + ".svg"))
        labels = [n.text for n in image.iter("{http://www.w3.org/2000/svg}text")]
        assert labels.count("Noisy repeat") == sum(not r["stable"] for r in data)
        for row in data:
            if row["stable"]:
                assert f"{row['stock'][0]:.2f}×" in labels


def test_joint_fit_chart_separates_nested_clocks_from_scaled_scans():
    folder = OUTPUT.parent / "benchmarks" / "development333"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    rows = json.loads(
        page.split('<script id="measurements" type="application/json">', 1)[1].split(
            "</script>", 1
        )[0]
    )
    assert len(rows) == 5
    clocks = []
    for i in range(8):
        doc = json.loads((folder / f"slot{i}.json").read_text())
        visits = {r["role"]: r for r in doc["results"] if r["phase"] == "timed"}
        clocks.append(
            [
                [t[0] for t in visits[k]["times"]]
                for k in ("stock", "control", "previous", "current")
            ]
        )
    times = np.array(clocks)
    pairs = [times.sum(axis=2), times[:, :, 64]]
    for n in (4, 32, 256):
        doc = json.loads((folder / f"scale-{n}.json").read_text())
        rounds = [{r["arm"]: r for r in group} for group in doc["rounds"][1:]]
        assert len(rounds) == 6
        pairs.append(np.array([[r[key]["ns"][0] for key in "ABC"] for r in rounds]))
    for row, t in zip(rows, pairs, strict=True):
        assert row["times"] == list(np.median(t, axis=0) / 1e9)
        assert row["stock"][0] == np.median(t[:, 0] / t[:, -1])
        assert row["control"][0] == np.median(t[:, 0] / t[:, 1])
        if t.shape[1] == 4:
            assert row["extra"][0] == np.median(t[:, 2] / t[:, 3])
        assert row["stable"] == (row["control"][1] >= 0.95 and row["control"][2] <= 1.05)
    # Round once from the paired ratios. The three-decimal report can change
    # the last digit if it is rounded a second time for a two-decimal label.
    home = (OUTPUT.parent.parent / "docs/guide/spectra.md").read_text()
    section = home.split("### Where did Gammapy save time?", 1)[1].split("\n### ", 1)[0]
    study = (folder / "README.md").read_text()
    for doc in (section, study):
        for row in rows[:2]:
            assert f"{row['stock'][0]:.2f}×" in doc
            assert f"**{row['extra'][0]:.2f}×**" in doc
        for seconds in (rows[0]["times"][0], rows[0]["times"][-1]):
            assert f"{seconds:.2f} s" in doc
    for name, group in (("tutorial", rows[:2]), ("scans", rows[2:])):
        for variant in ("", "-mobile"):
            svg = ElementTree.parse(folder / (name + variant + ".svg"))
            labels = [n.text for n in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in group)
            for r in group:
                if r["stable"]:
                    assert f"{r['stock'][0]:.2f}×" in labels


@pytest.mark.parametrize("task", ["construction", "lookup"])
def test_sdss_tables_show_all_clocks_and_preserve_host_pairing(task):
    from docs.benchmarks.development334 import confirmation
    from docs.benchmarks.development335 import report
    from scripts.compare_benchmarks import catalog_compare, name_compare

    if task == "construction":
        study, tasks = confirmation, confirmation.report.TASKS
        seed, page, scope = 334202612, catalog_compare(), "accelerate_table_rows()"
    else:
        study, tasks = report, report.TASKS
        seed, page, scope = 335202612, name_compare(), "accelerate_index_lookup()"
    assert page == (study.HERE / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    groups = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert len(groups) == 3
    jobs = study.load()
    rng = np.random.default_rng(seed)
    picked = rng.integers(12, size=(10000, 4, 12))
    for (size, n), group in zip(study.SIZES.items(), groups, strict=True):
        assert group["name"] == f"{n:,} rows"
        assert scope in group["code"]
        labels = []
        for row, key in zip(group["rows"], tasks, strict=True):
            assert row["operation"] == key
            if task == "lookup":
                assert "table.loc_indices[names]" in group["code"]
                assert group["code"].count("table.loc_indices[names]") == 2
            values = []
            for job in jobs:
                arm_times = []
                for triplet in job[size]["rounds"][1:]:
                    wall = {v["arm"]: v["ns"][key][0] for v in triplet}
                    arm_times.append([wall[a] for a in ("stock", "repeat", "rust")])
                values.append(arm_times)
            t = np.array(values)
            assert t.shape == (4, 12, 3)
            assert [row[k] for k in ("stock", "repeat", "scoped")] == list(
                np.median(t, axis=(0, 1)) / 1e6
            )
            for arm in (1, 2):
                ratios = t[:, :, 0] / t[:, :, arm]
                sample = np.hstack([ratios[i][picked[:, i]] for i in range(4)])
                interval = np.percentile(np.median(sample, axis=1), [2.5, 97.5])
                if arm == 1:
                    assert row["repeat_interval"] == list(interval)
                    stable = 0.95 <= interval[0] and interval[1] <= 1.05
                    assert row["stable"] == stable
                else:
                    assert [row["low"], row["high"]] == list(interval)
                    assert row["ratio"] == (np.median(ratios) if stable else None)
            labels.append(f"{row['ratio']:.2f}×" if stable else "Noisy repeat")
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(study.HERE / (size + suffix + ".svg"))
            found = [t.text for t in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert [label for label in found if label in labels] == labels


@pytest.mark.parametrize(
    "damage", ["order", "output", "nested", "routes", "host", "source", "missing"]
)
def test_sdss_confirmation_rejects_changed_evidence(damage):
    from docs.benchmarks.development334 import confirmation as study

    data = json.loads((study.HERE / "host0.json").read_bytes())
    d = data["tiers"]["super"]
    row = d["rounds"][1][0]
    if damage == "order":
        d["rounds"][1].reverse()
    elif damage == "output":
        row["observed"]["fits"] = "0" * 64
    elif damage == "nested":
        row["ns"]["fits job"] = row["ns"]["indexed rows"]
    elif damage == "routes":
        d["rounds"][0][-1]["routes"].clear()
    elif damage == "host":
        data["slot"] = 3
    elif damage == "source":
        d["info"]["sources"]["rust/src/table_rows.rs"] = "0" * 64
    elif damage == "missing":
        d["rounds"].pop()
    with pytest.raises(ValueError):
        study.validate(0, data, {s: study.report.read(s) for s in study.SIZES})


@pytest.mark.parametrize(
    "damage",
    [
        "name_order",
        "positions",
        "clock",
        "scoped",
        "routes",
        "size",
        "sources",
        "round",
        "order",
    ],
)
def test_catalog_lookup_rejects_invalid_measurements(damage):
    from docs.benchmarks.development335 import report

    data = json.loads((report.HERE / "host0.json").read_bytes())
    tier = data["tiers"]["super"]
    row = tier["rounds"][3][0]
    if damage == "name_order":
        row["observed"]["output"][3] = "0" * 64
    elif damage == "positions":
        row["observed"]["positions"] = "0" * 64
    elif damage == "clock":
        row["ns"]["selection"][1] = row["ns"]["positions"][1] - 1
    elif damage == "scoped":
        row["ns"]["selection"][0] = row["ns"]["fits job"][0]
    elif damage == "routes":
        tier["rounds"][0][-1]["routes"].clear()
    elif damage == "size":
        tier["info"]["requests"] *= 5
    elif damage == "sources":
        tier["info"]["sources"]["rust/src/index_lookup.rs"] = "1" * 64
    elif damage == "round":
        tier["rounds"].pop()
    elif damage == "order":
        tier["rounds"][2].reverse()
    with pytest.raises(ValueError):
        report.validate(0, data)


@pytest.mark.parametrize("dense", [False, True])
def test_sdss_comparisons_reconstruct_paired_results_from_the_same_visits(dense):
    if dense:
        from docs.benchmarks.development345 import charts, report

        seed, nrounds = 345202612, 8
        arms = ("stock", "repeat", "ordered", "rust")
        labels_ms = ("stock", "repeat", "previous", "scoped")
    else:
        from docs.benchmarks.development336 import charts, report

        seed, nrounds = 336202612, 10
        arms = ("stock", "repeat", "lookup", "manual", "rust")
        labels_ms = ("stock", "repeat", "previous", "baseline", "scoped")

    page = (report.HERE / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    if dense:
        assert "table.loc_indices[names]" in page and "dense_names=False" in page
    else:
        assert "table[positions]" in page and "accelerate_index_lookup(dense_names=False)" in page
    assert "records=False" in page
    groups = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    jobs = report.load()
    assert page == charts.interactive(list(charts.panels(jobs)))
    picked = np.random.default_rng(seed).integers(nrounds, size=(10000, 4, nrounds))
    for (size, n), group in zip(report.SIZES.items(), groups, strict=True):
        assert group["name"] == f"{n:,} rows"
        assert group["bands"] == (5 if size == "super" else 1)
        assert group["targets"] * group["bands"] == n
        times = []
        for job in jobs:
            rounds = job[size]["rounds"][1:]
            orders = [[v["arm"] for v in visits] for visits in rounds]
            for column in zip(*orders, strict=True):
                assert Counter(column) == dict.fromkeys(arms, 2)
            pairs = Counter((a, b) for row in orders for a, b in zip(row, row[1:], strict=False))
            assert pairs == dict.fromkeys(permutations(arms, 2), 2)
            host = []
            for visits in rounds:
                ns = {v["arm"]: v["ns"] for v in visits}
                host.append(
                    [[ns[a][t][0] for t in ("positions", "selection", "fits job")] for a in arms]
                )
            times.append(host)
        t = np.asarray(times)
        assert t.shape == (4, nrounds, len(arms), 3)
        positions, selection, whole = np.moveaxis(t, -1, 0)
        clocks = (positions, selection - positions, selection, whole)
        labels = []
        if dense:
            lookup, selection, whole = group["rows"]
            ordered = [lookup, group["gather"], selection, whole]
        else:
            ordered = [group["lookup"], *group["rows"]]
        for row, key, samples in zip(ordered, report.TASKS, clocks, strict=True):
            assert row["operation"] == key
            assert [row[k] for k in labels_ms] == list(np.median(samples, axis=(0, 1)) / 1e6)
            speed = [row["ratio"], row["low"], row["high"]]
            comparisons = [(0, 1, row["control"]), (0, -1, speed), (2, -1, row["additional"])]
            if not dense:
                comparisons.append((3, -1, row["manual_ratio"]))
            for a, b, measured in comparisons:
                ratios = samples[:, :, a] / samples[:, :, b]
                boot = np.hstack([ratios[i][picked[:, i]] for i in range(4)])
                interval = np.percentile(np.median(boot, axis=1), [2.5, 97.5])
                if b == 1:
                    assert row["stable"] == (0.95 <= interval[0] <= interval[1] <= 1.05)
                if b == 1 or row["stable"]:
                    assert measured == [np.median(ratios), *interval]
                else:
                    assert measured == [None] * 3
            if row["stable"] and key != ("gather" if dense else "positions"):
                labels.append(f"{row['ratio']:.2f}×")
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(report.HERE / (size + suffix + ".svg"))
            found = [t.text for t in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert [s for s in found if s.endswith("×")] == labels
            for source in ("Astropy", "Ordered" if dense else "Lookup", "Rastropy"):
                assert found.count(source) == 3
        if size == "large":
            home = (OUTPUT.parent.parent / "docs/guide/catalogs.md").read_text()
            section = home.split("## How fast is lookup by catalog name?", 1)[1].split("\n## ", 1)[
                0
            ]
            study = 345 if dense else 336
            alt = re.search(rf'development{study}/large\.svg" alt="([^"]+)"', section)
            assert alt and re.findall(r"[\d.]+×", alt[1]) == labels


@pytest.mark.parametrize("dense", [False, True])
def test_sdss_comparisons_suppress_all_speedups_on_unstable_repeat(dense):
    if dense:
        from docs.benchmarks.development345 import report
    else:
        from docs.benchmarks.development336 import report

    samples = np.ones((4, report.ROUNDS, len(report.ARMS)))
    samples[:, :, 1] = 2
    result = report.metrics(samples, "gather")
    assert not result["stable"]
    assert [result[k] for k in ("ratio", "low", "high")] == [None] * 3
    assert result["additional"] == [None] * 3
    if not dense:
        assert result["manual_ratio"] == [None] * 3


@pytest.mark.parametrize("damage", ["relabel", "routes", "output", "order", "source", "clock"])
@pytest.mark.parametrize("dense", [False, True])
def test_sdss_comparisons_reject_changed_evidence(damage, dense):
    if dense:
        from docs.benchmarks.development345 import report
    else:
        from docs.benchmarks.development336 import report

    data = json.loads((report.HERE / "host0.json").read_bytes())
    tier = data["tiers"]["large"]
    row = next(v for v in tier["rounds"][3] if v["arm"] == "rust")
    if damage == "relabel":
        row["relabel"]["list_gathers"] = 0
    elif damage == "routes":
        route = "table.index_lookup.runs|rust|ascii" if dense else "table.gather|rust|positions"
        del tier["rounds"][0][-1]["routes"][route]
    elif damage == "output":
        row["observed"]["fits"] = "0" * 64
    elif damage == "order":
        tier["rounds"][3].reverse()
    elif damage == "source":
        tier["info"]["sources"]["rust/src/index_dense.rs"] = "0" * 64
    elif damage == "clock":
        row["ns"]["selection"][0] = row["ns"]["positions"][0]
    with pytest.raises(ValueError):
        report.validate(0, data, report.previous.load()[0])


def test_wstat_normalization_charts_keep_host_pairs_and_noisy_control():
    folder = OUTPUT.parent / "benchmarks" / "development337"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(data.split("</script>")[0])
    assert len(rows) == 7
    clocks = []
    for i in range(8):
        doc = json.loads((folder / f"slot{i}.json").read_text())
        visits = {r["role"]: r for r in doc["results"] if r["phase"] == "timed"}
        assert len(visits) == 4
        clocks.append(
            [
                [t[0] for t in visits[k]["times"]]
                for k in ("stock", "control", "previous", "current")
            ]
        )
    t = np.array(clocks)
    assert t.shape == (8, 4, 109)
    pairs = [t.sum(axis=2), t[:, :, 72] + t[:, :, 105], t[:, :, 72], t[:, :, 105]]
    for n in (4, 32, 256):
        doc = json.loads((folder / f"scale-{n}.json").read_text())
        rounds = [{r["arm"]: r for r in group} for group in doc["rounds"][1:]]
        assert len(rounds) == 8
        pairs.append(np.array([[r[k]["ns"][0] for k in "ABCD"] for r in rounds]))
    samples = np.random.default_rng(3172026).integers(8, size=(10000, 8))
    for row, clocks in zip(rows, pairs, strict=True):
        assert row["times"] == list(np.median(clocks, axis=0) / 1e9)
        for label, a, b in (("control", 0, 1), ("stock", 0, 3), ("extra", 2, 3)):
            r = clocks[:, a] / clocks[:, b]
            bounds = np.percentile(np.median(r[samples], axis=1), [2.5, 97.5])
            assert row[label] == [np.median(r), *bounds]
        assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
    assert not rows[5]["stable"] and rows[5]["decision"] == "Unstable"
    assert rows[6]["incremental"] == "Inconclusive"
    home = (OUTPUT.parent.parent / "docs/guide/spectra.md").read_text()
    section = home.split("### Where did Gammapy save time?", 1)[1].split("\n### ", 1)[0]
    for doc in (section, (folder / "README.md").read_text()):
        assert "development337" in doc and "batch=True" in doc
        for row in rows[:4]:
            if row["stable"]:
                assert f"{row['stock'][0]:.2f}×" in doc
    for name, group in (("tutorial", rows[:4]), ("scans", rows[4:])):
        for variant in ("", "-mobile"):
            svg = ElementTree.parse(folder / (name + variant + ".svg"))
            labels = [n.text for n in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in group)
            for r in group:
                assert (f"{r['stock'][0]:.2f}×" in labels) == r["stable"]


def test_energy_slice_charts_compare_matched_hosts_and_sweep_sizes():
    folder = OUTPUT.parent / "benchmarks" / "development338"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(data.split("</script>")[0])
    assert len(rows) == 6
    measures = []
    for i in range(8):
        doc = json.loads((folder / f"slot{i}.json").read_text())
        visits = {r["role"]: r for r in doc["results"] if r["phase"] == "timed"}
        assert len(visits) == 4
        arms = []
        for k in ("stock", "control", "previous", "current"):
            times = [v[0] for v in visits[k]["times"]]
            slices = [v[0] for v in visits[k]["slices"]]
            assert len(times) == 109 and len(slices) == 41
            arms.append([sum(times), times[72] + times[105], sum(slices)])
        measures.append(arms)
    pairs = list(np.array(measures).transpose(2, 0, 1))
    for n in (4, 16, 64):
        doc = json.loads((folder / f"scale-{n}.json").read_text())
        rounds = [{r["arm"]: r for r in group} for group in doc["rounds"][1:]]
        clocks = np.array([[[t[0] for t in r[k]["clocks"]] for k in "ABC"] for r in rounds])
        assert clocks.shape == (6, 3, 29)
        pairs.append(clocks.sum(axis=2))
    for row, clocks in zip(rows, pairs, strict=True):
        count, arms = clocks.shape
        samples = np.random.default_rng(3172026).integers(count, size=(10000, count))
        assert row["times"] == list(np.median(clocks, axis=0) / 1e9)
        for label, a, b in (
            ("control", 0, 1),
            ("stock", 0, -1),
            ("extra", 2 if arms == 4 else 0, -1),
        ):
            ratios = clocks[:, a] / clocks[:, b]
            bounds = np.percentile(np.median(ratios[samples], axis=1), [2.5, 97.5])
            assert row[label] == [np.median(ratios), *bounds]
        assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
        assert row["stable"] == (row["decision"] != "Unstable")
    home = (OUTPUT.parent.parent / "docs/guide/spectra.md").read_text()
    section = home.split("### Where did Gammapy save time?", 1)[1].split("\n### ", 1)[0]
    for doc in (section, (folder / "README.md").read_text()):
        assert "development338" in doc and "accelerate_gammapy_regions()" in doc
        for row in rows[:3]:
            if row["stable"]:
                assert f"{row['stock'][0]:.2f}×" in doc
    for name, group in (("tutorial", rows[:3]), ("scans", rows[3:])):
        for variant in ("", "-mobile"):
            svg = ElementTree.parse(folder / (name + variant + ".svg"))
            labels = [n.text for n in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in group)
            for r in group:
                assert (f"{r['stock'][0]:.2f}×" in labels) == r["stable"]


def test_fits_charts_use_the_same_paired_clocks_as_the_archives():
    cards = OUTPUT.parent / "benchmarks/development339"
    ccd = cards.with_name("development340")
    page = (cards / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    block = page.split('<script id="measurements" type="application/json">')[1]
    groups = json.loads(block.split("</script>")[0])
    assert list(groups) == ["tables", "kepler", "copy", "hdu", "pipeline"]
    arms = ["stock", "control", "previous", "current"]

    def rounds(folder, name, n):
        data = json.loads((folder / (name + ".json")).read_bytes())
        assert len(data["rounds"]) == n + 1
        return data["rounds"][1:]

    def paired(name):
        if name == "tables":
            data = rounds(cards, name, 16)
            for key in ("metadata", "quarter", "eight", "seventeen", "sdss"):
                yield [[g["samples"][a]["rows"][key]["wall"] for a in arms] for g in data]
        elif name == "kepler":
            data = rounds(cards, name, 8)
            for key in ("elapsed_ns", "cell-08", "search_cell_ns"):
                yield [
                    [
                        (row["cell_wall_ns"] if key == "cell-08" else row)[key]
                        for row in (g["samples"][arm] for arm in arms)
                    ]
                    for g in data
                ]
        else:
            for tier in ("medium", "large", "super"):
                values = []
                for group in rounds(ccd, tier, 12):
                    tasks = {v["arm"]: v["tasks"][name] for v in group}
                    values.append([tasks[a]["wall"] / tasks[a]["count"] for a in arms])
                yield values

    for name, rows in groups.items():
        folder = cards if name in ("tables", "kepler") else ccd
        seed = 2782026 if folder == cards else 3402026
        for row, clocks in zip(rows, paired(name), strict=True):
            values = np.array(clocks)
            n = len(values)
            choices = np.random.default_rng(seed).integers(n, size=(10000, n))
            np.testing.assert_allclose(row["times"], np.median(values, axis=0) / 1e9, rtol=1e-14)
            for label, a, b in (("stock", 0, 3), ("extra", 2, 3), ("control", 0, 1)):
                ratios = values[:, a] / values[:, b]
                bounds = np.quantile(np.median(ratios[choices], axis=1), [0.025, 0.975])
                np.testing.assert_allclose(row[label], [np.median(ratios), *bounds], rtol=1e-14)
            assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
            for verdict, key in (("decision", "stock"), ("incremental", "extra")):
                mid, lo, hi = row[key]
                expected = "Inconclusive"
                if mid > 1.05 and lo > 1:
                    expected = "Faster"
                elif mid < 0.95 and hi < 1:
                    expected = "Slower"
                assert row[verdict] == (expected if row["stable"] else "Unstable")
        for variant in ("", "-mobile"):
            svg = ElementTree.parse(folder / (name + variant + ".svg"))
            labels = [n.text for n in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in rows)
            assert [v for v in labels if v.endswith("×")] == [
                f"{r['stock'][0]:.2f}×" for r in rows if r["stable"]
            ]


@pytest.mark.parametrize("study", [341, 344])
def test_crab_comparison_checks_all_four_arms_and_nested_timings(study):
    folder = OUTPUT.parent / "benchmarks" / f"development{study}"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(data.split("</script>")[0])
    measures = []
    for i in range(8):
        doc = json.loads((folder / f"slot{i}.json").read_text())
        visits = {r["role"]: r for r in doc["results"] if r["phase"] == "timed"}
        arms = []
        for key in ("stock", "control", "previous", "current"):
            visit = visits[key]
            times = [v[0] for v in visit["times"]]
            slices = [v[0] for v in visit["slices"]]
            assert len(times) == 109 and len(slices) == 41
            values = [sum(times), times[72] + times[105], sum(slices)]
            for n in (256, 2048, 16384):
                batch = visit["copies"][str(n)]
                assert batch["hits"] == (n if key == "current" else 0)
                values.append(batch["times"][0])
            arms.append(values)
        measures.append(arms)
    pairs = np.asarray(measures).transpose(2, 0, 1)
    assert pairs.shape == (6, 8, 4)
    draws = np.random.default_rng(3172026).integers(8, size=(10000, 8))
    for row, clocks in zip(rows, pairs, strict=True):
        assert row["times"] == list(np.median(clocks, axis=0) / 1e9)
        for label, a, b in (("control", 0, 1), ("stock", 0, 3), ("extra", 2, 3)):
            ratios = clocks[:, a] / clocks[:, b]
            bounds = np.percentile(np.median(ratios[draws], axis=1), [2.5, 97.5])
            assert row[label] == [np.median(ratios), *bounds]
        assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
        for field in ("decision", "incremental"):
            assert row["stable"] == (row[field] != "Unstable")
    for name, subset in (("tutorial", rows[:3]), ("copies", rows[3:])):
        for suffix in ("", "-mobile"):
            image = ElementTree.parse(folder / f"{name}{suffix}.svg")
            labels = " ".join(image.getroot().itertext())
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in subset)
            for row in subset:
                if row["stable"]:
                    assert f"{row['stock'][0]:.2f}×" in labels
    home = (
        OUTPUT.parent.parent
        / ("docs/guide/spectra.md" if study == 344 else "docs/guide/coordinates.md")
    ).read_text()
    for doc in (home, (folder / "README.md").read_text()):
        assert "accelerate_wcs_copies()" in doc
        if study == 344:
            assert "accelerate_gammapy_regions(maps=True)" in doc
            assert "RegionNDMap.copy()" in doc
        assert "copies-mobile.svg" in doc
        for row in rows[3:]:
            if row["stable"]:
                assert f"{row['stock'][0]:.2f}×" in doc


def test_ztf_quantity_charts_compare_fresh_cells_and_direct_arrays():
    folder = OUTPUT.parent / "benchmarks" / "development342"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(data.split("</script>")[0])
    assert len(rows) == 6
    records = [json.loads((folder / f"slot{i}.json").read_text())["records"] for i in range(8)]
    draws = np.random.default_rng(3422026).integers(8, size=(10000, 8))
    arms = ("stock", "repeat", "prior", "current", "array")
    sizes = {"medium": 16_384, "large": 131_072, "super": 899_259}
    for j, task in enumerate(("collect", "total")):
        group = rows[3 * j : 3 * j + 3]
        for row, (tier, n) in zip(group, sizes.items(), strict=True):
            assert (row["task"], row["tier"], row["n"]) == (task, tier, n)
            samples = []
            for record in records:
                visits = {v["arm"]: v for v in record[tier + "-timed"]}
                assert set(visits) == set(arms)
                for v in visits.values():
                    assert v["state"] == visits["stock"]["state"]
                    assert v["state"]["values"][:2] == ["<f4", [n, 2]]
                    assert (
                        v["clocks"]["ready"][0] + v["clocks"]["collect"][0]
                        < v["clocks"]["total"][0]
                    )
                samples.append([visits[arm]["clocks"][task][0] for arm in arms])
            ns = np.array(samples)
            assert row["times"] == list(np.median(ns, axis=0) / 1e6)
            for label, a, b in (("control", 0, 1), ("stock", 0, 3), ("prior", 2, 3)):
                ratios = ns[:, a] / ns[:, b]
                limits = np.percentile(np.median(ratios[draws], axis=1), [2.5, 97.5])
                assert row[label] == [np.median(ratios), *limits]
            assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(folder / f"{task}{suffix}.svg")
            labels = [t.text for t in svg.findall(".//{*}text")]
            for name in ("Astropy", "Prior", "Array", "Rastropy"):
                assert labels.count(name) == 3
            for row in group:
                if row["stable"]:
                    assert f"{row['stock'][0]:.2f}×" in labels
                for arm in (0, 2, 3, 4):
                    assert f"{row['times'][arm]:,.3f} ms" in labels
    home = (OUTPUT.parent.parent / "docs/guide/coordinates.md").read_text()
    for doc in (home, (folder / "README.md").read_text()):
        assert "accelerate_quantities()" in doc and "collect-mobile.svg" in doc
        for row in (rows[2], rows[5]):
            assert f"{row['stock'][0]:.2f}×" in doc


def test_iteration_charts_check_all_host_pairs_and_cannot_time_a_missing_list():
    folder = OUTPUT.parent / "benchmarks" / "development343"
    page = (folder / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(data.split("</script>")[0])
    assert len(rows) == 6
    records = [json.loads((folder / f"slot{i}.json").read_text())["records"] for i in range(8)]
    draws = np.random.default_rng(3432026).integers(8, size=(10000, 8))
    for index, task in enumerate(("iteration", "total")):
        arms = ["stock", "repeat", "prior", "current"]
        if task == "total":
            arms.append("array")
        group = rows[index * 3 : index * 3 + 3]
        for row, (tier, n) in zip(
            group, [("medium", 16384), ("large", 131072), ("super", 899259)], strict=True
        ):
            assert (row["task"], row["tier"], row["n"]) == (task, tier, n)
            clocks = []
            for record in records:
                visits = {v["arm"]: v for v in record[tier + "-timed"]}
                assert "iteration" not in visits["array"]["clocks"]
                assert visits["array"]["verified_rows"] == 0
                for name in arms[:4]:
                    observed = visits[name]
                    assert observed["verified_rows"] == n
                    assert observed["state"] == visits["array"]["state"]
                    times = observed["clocks"]
                    assert times["iteration"][0] < times["ready"][0] < times["total"][0]
                clocks.append([visits[a]["clocks"][task][0] for a in arms])
                warm = next(v for v in record[tier + "-warm"] if v["arm"] == "current")
                assert warm["calls"]["Quantity.__iter__|rust|measurement"] == n
            ns = np.array(clocks)
            assert row["times"] == list(np.median(ns, axis=0) / 1e6)
            for label, a, b in (("control", 0, 1), ("stock", 0, 3), ("prior", 2, 3)):
                ratios = ns[:, a] / ns[:, b]
                limits = np.percentile(np.median(ratios[draws], axis=1), [2.5, 97.5])
                assert row[label] == [np.median(ratios), *limits]
            assert row["stable"] == (0.95 <= row["control"][1] <= row["control"][2] <= 1.05)
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(folder / f"{task}{suffix}.svg")
            labels = [t.text for t in svg.findall(".//{*}text")]
            assert labels.count("Array") == (3 if task == "total" else 0)
            for name in ("Astropy", "Prior", "Rastropy"):
                assert labels.count(name) == 3
            for row in group:
                if row["stable"]:
                    assert f"{row['stock'][0]:.2f}×" in labels
                else:
                    assert "Noisy repeat" in labels
                for a in range(len(arms)):
                    if a != 1:
                        assert f"{row['times'][a]:,.3f} ms" in labels
    for doc in (
        (OUTPUT.parent.parent / "docs/guide/coordinates.md").read_text(),
        (folder / "README.md").read_text(),
    ):
        assert "list(degrees)" in doc and "iteration-mobile.svg" in doc
        for row in [rows[2], rows[5]]:
            if row["decision"] == "Faster":
                assert f"{row['stock'][0]:.2f}×" in doc
