"""Render small stored reports and execute their JS against a minimal Node DOM."""

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
LABELS = {
    "grouped_median": "Grouped median",
    "grouped_std": "Grouped standard deviation",
    "grouped_var": "Grouped variance",
    "grouped_min": "Grouped minimum",
    "grouped_max": "Grouped maximum",
    "epoch_catalog": "Epoch catalog summary",
    "epoch_catalog_wide": "Epoch summary · wide IDs",
    "epoch_catalog_string": "Epoch summary · string IDs",
    "epoch_catalog_multikey": "Epoch summary · source + band",
    "epoch_catalog_multikey_wide": "Epoch summary · wide ID + band",
    "table_group_multi": "Group integer keys",
    "table_unique_multi": "Unique integer keys",
    "table_group_u64": "Group unsigned 64-bit IDs",
    "table_unique_u64": "Unique unsigned 64-bit IDs",
    "time_datetime64_day": "UTC → datetime64 days",
    "time_datetime64_minute": "UTC → datetime64 minutes",
    "histogram_uniform": "Uniform-bin histogram",
    "histogram_blocks": "Bayesian Blocks histogram",
    "histogram_blocks_edges": "Bayesian Blocks edges",
    "histogram_scott": "Scott-rule histogram",
    "image_wavelet": "Wavelet filtering",
    "image_dog": "Difference of Gaussians",
}
NODE = shutil.which("node")


def passed(case, elements=8192, verdict="faster", controls=None):
    row = {
        "case": case,
        "status": "passed",
        "elements": elements,
        "backend": "rust",
        "dispatch": [{"operation": "fixture", "backend": "rust", "calls": 1}],
        "timings": {"astropy": {"median_seconds": 1.0}, "rastropy": {"median_seconds": 0.01}},
        "speedup": 100.0,
        "speedup_bootstrap_95_interval": [80.0, 120.0],
        "aa_ratio": 1.0,
        "performance_verdict": verdict,
    }
    if controls:
        row["algorithm_controls"] = controls
        for label, control in controls.items():
            row["timings"][control["timing_key"]] = {
                "median_seconds": control.pop("fixture_seconds")
            }
    return row


def control(label, seconds, rust_ratio, interval):
    return {
        label: {
            "timing_key": "control:" + label,
            "parity": {
                "status": "passed_on_benchmark_input",
                "warnings": [],
                "rtol": 0.0,
                "atol": 0.0,
            },
            "speedup_vs_astropy": 1.0 / seconds if seconds else 0.0,
            "rastropy_speedup_vs_control": rust_ratio,
            "rastropy_vs_control_bootstrap_95_interval": interval,
            "interpretation": (
                "descriptive paired comparison; no separate control/control noise screen"
            ),
            "fixture_seconds": seconds,
        }
    }


def render(directory, payloads, metadata=None):
    inputs = {}
    for name, rows in payloads.items():
        path = directory / (name + ".json")
        path.write_text(
            json.dumps(
                {"metadata": {"repeats": 7, **(metadata or {}).get(name, {})}, "results": rows}
            )
        )
        inputs[path] = path.read_bytes()
    subprocess.run(
        [sys.executable, str(PROJECT / "docs/generate_report.py"), "--directory", str(directory)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert all(path.read_bytes() == original for path, original in inputs.items())
    return directory / "report.html", (directory / "results.md").read_text()


def dom(report):
    if NODE is None:
        pytest.skip("Node is unavailable for the DOM execution check")
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
function element() {
 return {value:'', textContent:'', innerHTML:'', children:[], hidden:false,
  append(child) { this.children.push(child); if(!this.value) this.value=child.value; },
  addEventListener() {}};
}
const document = {
 querySelector(selector) {
  if(!nodes.has(selector)) nodes.set(selector,element());
  return nodes.get(selector);
 },
 createElement() { return element(); }
};
const context = {document};
vm.createContext(context);
// Keep the ten-second execution limit for the entire script and all
// redraws, independent of cold Node startup on shared CI runners.
const budget = 10000;
const start = performance.now();
vm.runInContext(source, context, {timeout:budget});
const result = {options: document.querySelector('#tier').children
 .map(o=>[o.value,o.textContent]), views:{}};
for (const option of document.querySelector('#tier').children) {
 document.querySelector('#tier').value=option.value;
 const remaining = Math.ceil(budget - (performance.now() - start));
 if(remaining <= 0) throw new Error("Report rendering exceeded its time budget");
 vm.runInContext("draw()", context, {timeout:remaining});
 result.views[option.value] = {
  description:document.querySelector('#description').textContent,
  provenance:document.querySelector('#provenance').innerHTML,
  chart:document.querySelector('#chart').innerHTML,
  table:document.querySelector('#table').innerHTML,
  controls:document.querySelector('#controls').innerHTML,
  controlsHidden:document.querySelector('#algorithm-controls').hidden,
 };
}
process.stdout.write(JSON.stringify(result));
"""
    output = subprocess.run(
        [NODE, "-e", script, str(report)], check=True, capture_output=True, text=True, timeout=45
    )
    return json.loads(output.stdout)


def test_new_case_labels_counts_skips_and_inconclusive_styling(tmp_path):
    rows = [passed(case, elements=256 + index) for index, case in enumerate(LABELS)]
    rows[0]["performance_verdict"] = "inconclusive"
    rows += [
        {"case": "huge_input", "status": "skipped", "reason": "memory budget"},
        {"case": "invalid_input", "status": "failed", "error": "parity failed"},
    ]
    report, markdown = render(
        tmp_path,
        {
            "balanced": rows,
            "ragged": [passed("grouped_median", 391)],
            "observed": [passed("grouped_median", 17)],
        },
    )
    result = dom(report)
    assert result["options"] == [
        ["balanced", "Balanced groups"],
        ["ragged", "Ragged groups"],
        ["observed", "Observed inputs"],
    ]
    balanced = result["views"]["balanced"]
    assert (
        f"{len(LABELS)} parity passes" in balanced["description"]
        and "2 skips/failures" in balanced["description"]
    )
    assert "1 million" not in balanced["description"]
    for index, label in enumerate(LABELS.values()):
        assert label in balanced["table"] and label in balanced["chart"]
        assert f"{256 + index} elements" in balanced["chart"]
    assert 'style="opacity:0.3"' in balanced["chart"] and "100.0× *" in balanced["chart"]
    assert "skipped: memory budget" in balanced["table"]
    assert "failed: parity failed" in balanced["table"]
    assert "| Verdict |" in markdown and "| inconclusive |" in markdown
    assert balanced["controlsHidden"] and not balanced["controls"]


def test_algorithm_controls_keep_named_ratio_interpretation_and_intervals(tmp_path):
    numpy = passed(
        "grouped_median", controls=control("numpy_histogram_integer_bins", 0.02, 2.0, [1.8, 2.2])
    )
    fft = passed("image_wavelet", controls=control("astropy_convolve_fft", 0.005, 0.5, [0.4, 0.6]))
    report, markdown = render(tmp_path, {"balanced": [numpy, fft]})
    controls = dom(report)["views"]["balanced"]
    assert not controls["controlsHidden"]
    display = controls["controls"]
    for text in (
        "NumPy histogram (integer bins)",
        "Existing Astropy convolve_fft",
        "2.00×",
        "0.50×",
        "1.80–2.20×",
        "0.40–0.60×",
        "0.020000s",
        "passed_on_benchmark_input",
        "no separate control/control noise screen",
    ):
        assert text in display and text in markdown
    assert "Rastropy vs named control" in display
    assert "Rastropy speedup vs named control" in markdown
    assert "pure language effect" in report.read_text()
    assert "100.00×" in controls["table"]  # Main public-Astropy comparison stays separate.


def test_control_labels_and_interpretations_are_html_escaped(tmp_path):
    label = "NumPy <img src=x>"
    details = control(label, 0.02, 2.0, [1.8, 2.2])
    details[label]["interpretation"] = "descriptive <script>alert(1)</script>"
    report, markdown = render(tmp_path, {"balanced": [passed("grouped_median", controls=details)]})
    rendered = dom(report)["views"]["balanced"]["controls"]
    assert "&lt;img src=x&gt;" in rendered and "<img" not in rendered
    assert "&lt;script&gt;" in rendered and "<script>" not in rendered
    assert "&lt;img src=x&gt;" in markdown and "<img" not in markdown
    assert "&lt;script&gt;" in markdown and "<script>" not in markdown


def test_zero_recorded_values_and_empty_reports_are_not_invented(tmp_path):
    row = passed(
        "histogram_uniform", elements=0, controls=control("NumPy histogram", 0.0, 0.0, [0.0, 0.0])
    )
    report, markdown = render(tmp_path, {"balanced": [row], "ragged": []})
    result = dom(report)
    assert "0 elements" in result["views"]["balanced"]["chart"]
    assert "0.000000s" in result["views"]["balanced"]["controls"]
    assert "0.00–0.00×" in result["views"]["balanced"]["controls"]
    assert "| histogram_uniform | 0 |" in markdown
    assert "0 parity passes" in result["views"]["ragged"]["description"]
    assert result["views"]["ragged"]["controlsHidden"]
    assert not result["views"]["ragged"]["controls"]


def test_renderer_does_not_import_measured_library():
    source = (PROJECT / "docs/generate_report.py").read_text()
    imports = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    assert not any(
        module.split(".")[0] in {"rastropy", "astropy", "numpy", "benchmarks"} for module in imports
    )


def test_chart_keeps_large_speedups_and_subparity_intervals_inside_plot(tmp_path):
    import xml.etree.ElementTree as ET

    fast = passed("grouped_median")
    fast["speedup"] = 12_000.0
    fast["speedup_bootstrap_95_interval"] = [10_000.0, 15_000.0]
    slow = passed("grouped_min")
    slow["speedup"] = 0.01
    slow["speedup_bootstrap_95_interval"] = [0.005, 0.015]
    slow["performance_verdict"] = "slower"
    report, _ = render(tmp_path, {"balanced": [fast, slow]})
    chart = dom(report)["views"]["balanced"]["chart"]
    assert "10000×" in chart
    svg = ET.fromstring(chart)
    for rectangle in svg.findall("rect"):
        start, width = float(rectangle.attrib["x"]), float(rectangle.attrib["width"])
        assert 170 <= start <= 606 and start + width <= 606 + 1e-9
    for line in svg.findall("line"):
        for name in ("x1", "x2"):
            assert 170 <= float(line.attrib[name]) <= 606


def test_compiled_control_and_planned_report_labels(tmp_path):
    names = {
        "compiled_controls": "Compiled algorithm controls",
        "observed_photometry_g": "Observed photometry · G band",
        "observed_photometry_all": "Observed photometry · all bands",
        "histogram_medium": "Histograms · medium tier",
        "histogram_large": "Histograms · large tier",
        "histogram_super": "Histograms · super tier",
        "ragged": "Ragged groups",
        "observed": "Observed inputs",
        "resource_guards": "Resource guard checks",
    }
    compiled = {}
    labels = {
        "astropy_ufunc_reduceat": "Existing Astropy ufunc.reduceat",
        "numpy_regular_cadence_reduction": "NumPy regular-cadence reduction",
        "numpy_regular_cadence_pipeline": "NumPy regular-cadence pipeline",
    }
    for label in labels:
        compiled.update(control(label, 0.02, 2.0, [1.8, 2.2]))
    rows = {name: [passed("grouped_min", elements=17)] for name in names}
    rows["compiled_controls"] = [passed("grouped_min", elements=17, controls=compiled)]
    report, markdown = render(tmp_path, rows)
    result = dom(report)
    assert dict(result["options"]) == names
    for name in ("observed", "observed_photometry_g", "observed_photometry_all"):
        assert "Observed inputs" in result["views"][name]["description"]
        assert "Seeded synthetic" not in result["views"][name]["description"]
    for label in labels.values():
        assert label in markdown
        assert label in result["views"]["compiled_controls"]["controls"]


def test_multikey_report_datasets_and_lexsort_controls_have_friendly_labels(tmp_path):
    datasets = {
        "smoke": "Smoke tier",
        "medium": "Medium tier",
        "large": "Large tier",
        "super": "Super tier",
        "observed_all": "Observed photometry · all bands",
        "observed_g": "Observed photometry · g band",
        "resource_guards": "Resource guard checks",
    }
    labels = {
        "numpy_lexsort": "NumPy lexsort",
        "numpy_lexsort_regular_pipeline": "NumPy lexsort + regular-cadence pipeline",
        "numpy_lexsort_padded_pipeline": "NumPy lexsort + padded-group pipeline",
    }
    controls = {}
    for label in labels:
        controls.update(control(label, 0.02, 2.0, [1.8, 2.2]))
    cases = [
        "epoch_catalog_multikey",
        "epoch_catalog_multikey_wide",
        "table_group_multi",
        "table_unique_multi",
        "table_group_u64",
        "table_unique_u64",
    ]
    rows = {
        name: [passed(case, elements=17 + index) for index, case in enumerate(cases)]
        for name in datasets
    }
    rows["observed_all"][0] = passed(cases[0], elements=136196, controls=controls)
    rows["resource_guards"] = [
        {"case": "epoch_catalog_multikey", "status": "skipped", "reason": "memory budget"}
    ]
    report, markdown = render(tmp_path, rows)
    rendered = dom(report)
    assert rendered["options"] == list(map(list, datasets.items()))
    for name in ("observed_all", "observed_g"):
        assert "Observed inputs" in rendered["views"][name]["description"]
        assert "Seeded synthetic" not in rendered["views"][name]["description"]
    for name in ("smoke", "medium", "large", "super"):
        assert "Seeded synthetic" in rendered["views"][name]["description"]
    for case in cases:
        assert LABELS[case] in rendered["views"]["medium"]["chart"]
        assert LABELS[case] in rendered["views"]["medium"]["table"]
    display = rendered["views"]["observed_all"]["controls"]
    assert not rendered["views"]["observed_all"]["controlsHidden"]
    for label in labels.values():
        assert label in display and label in markdown
    assert "136,196" in display
    assert "2.00×" in display and "1.80–2.20×" in display
    assert "no separate control/control noise screen" in display
    assert "skipped: memory budget" in rendered["views"]["resource_guards"]["table"]


def test_source_index_selects_revision_by_both_filename_and_digest(tmp_path):
    index = {
        "revisions": [
            {
                "id": "primary",
                "source_sha256": "a" * 64,
                "archive": "primary-source.tar.gz",
                "reports": ["balanced.json"],
            },
            {
                "id": "supplement",
                "source_sha256": "b" * 64,
                "archive": "control-source.tar.gz",
                "reports": ["ragged.json"],
            },
            {
                "id": "wrong digest",
                "source_sha256": "c" * 64,
                "archive": "wrong-source.tar.gz",
                "reports": ["balanced.json"],
            },
        ]
    }
    (tmp_path / "source-index.json").write_text(json.dumps(index))
    rows = {
        name: [passed("grouped_median")] for name in ["balanced", "ragged", "compiled_controls"]
    }
    metadata = {
        "balanced": {"source_sha256": "a" * 64},
        "ragged": {"source_sha256": "b" * 64},
        "compiled_controls": {"source_sha256": "b" * 64},
    }
    report, markdown = render(tmp_path, rows, metadata)
    result = dom(report)["views"]
    assert 'href="primary-source.tar.gz"' in result["balanced"]["provenance"]
    assert 'href="control-source.tar.gz"' in result["ragged"]["provenance"]
    assert "a" * 64 in result["balanced"]["provenance"]
    assert "b" * 64 in result["ragged"]["provenance"]
    assert "unindexed for this report/digest" in result["compiled_controls"]["provenance"]
    assert '.tar.gz"' not in result["compiled_controls"]["provenance"]
    assert "wrong-source.tar.gz" not in markdown
    assert "renderer does not validate archive contents" in markdown


def test_legacy_index_and_missing_source_digest_remain_explicit(tmp_path):
    index = {
        "experiments": [
            {"report": "observed.json", "source_sha256": "a" * 64, "archive": "legacy.tar.gz"},
            {"report": "balanced.json", "source_sha256": "b" * 64, "archive": "unknown.tar.gz"},
        ]
    }
    (tmp_path / "source-index.json").write_text(json.dumps(index))
    rows = {"observed": [passed("grouped_median")], "balanced": [passed("grouped_median")]}
    report, markdown = render(tmp_path, rows, {"observed": {"source_sha256": "a" * 64}})
    result = dom(report)["views"]
    assert 'href="legacy.tar.gz"' in result["observed"]["provenance"]
    assert "legacy index" in result["observed"]["provenance"]
    assert "unrecorded" in result["balanced"]["provenance"]
    assert "unindexed for this report/digest" in result["balanced"]["provenance"]
    assert "unknown.tar.gz" not in markdown
