"""Functional optional-Lightkurve benchmark tests; no synthetic timing results.

Root may supply RASTROPY_BENCHMARK_KEPLER for the exact observed route tests.
The preparer does not execute these tests or scientific/native code.
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import lightkurve as runner
from benchmarks.lightkurve_support import observer, protocol
from benchmarks.timeseries_support import snapshot


def test_list_does_not_import_scientific_packages():
    source = r"""
import importlib.abc, runpy, sys
blocked = {'lightkurve', 'astropy', 'numpy', 'rastropy'}
class Deny(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in blocked:
            raise RuntimeError('scientific import during --list: ' + fullname)
sys.meta_path.insert(0, Deny())
sys.argv = ['benchmarks.lightkurve', '--list']
runpy.run_module('benchmarks.lightkurve', run_name='__main__')
assert not any(name.split('.')[0] in blocked for name in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", source], capture_output=True, text=True, check=True
    )
    value = json.loads(result.stdout)
    assert value["cases"] == protocol.CASES and len(value["cases"]) == 2
    assert value["policy"]["rounds"] == 12 and value["policy"]["automatic_retry"] is False


@pytest.mark.parametrize("case", protocol.CASES)
def test_missing_observed_input_is_unsupported_without_worker(case, tmp_path):
    output = tmp_path / "out"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "benchmarks.lightkurve",
            "--case",
            case,
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2, result.stderr
    value = json.loads((output / "summary.json").read_text())
    assert value["results"][0]["status"] == "unsupported"
    assert value["publication_qualified"] is False and value["project_votes"] == 0
    assert not (output / case / "artifacts").exists()
    assert not (output / case / "plan.json").exists()


def test_modified_observed_file_is_refused_without_scientific_import(tmp_path):
    source = tmp_path / "wrong.fits"
    source.write_bytes(b"not the immutable observed Kepler fixture")
    with pytest.raises(ValueError, match="differs"):
        runner.kepler_input(SimpleNamespace(kepler=source, fetch_kepler=False), tmp_path)


def test_observer_preserves_payload_masks_metadata_and_aliases(tmp_path):
    np = pytest.importorskip("numpy")
    lk = pytest.importorskip("lightkurve")
    from astropy.io.fits.card import UNDEFINED
    from astropy.time import Time

    bits = np.array([0x7FC12345, 0x80000000, 0x3F800000], dtype=np.uint32)
    quality = np.array([True, False, True])
    curve = lk.KeplerLightCurve(
        time=Time([120.5, 120.6, 120.9], format="bkjd", scale="tdb"),
        flux=bits.view(np.float32),
        flux_err=np.ones(3, dtype=np.float32),
        meta={
            "MISSION": "Kepler",
            "TARGETID": 10666592,
            "LABEL": "payload-test",
            "QUALITY_BITMASK": "default",
            "QUALITY_MASK": quality,
            "UNDEFINED": UNDEFINED,
        },
    )
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    observed = observer.Snapshot(store).lightcurve(curve)
    flux = next(row for row in observed["arrays"] if row["label"] == "flux.data")
    assert flux["payload_sha256"] == hashlib.sha256(bits.tobytes()).hexdigest()
    assert observed["time_format_classes"]["time"] == "lightkurve.time.TimeBKJD"
    assert any(
        item["value"].get("type") == "astropy.io.fits.card.Undefined"
        for item in observed["meta"]["ordered_items"]
    )
    aliases = observed["array_alias_observations"]
    assert aliases["all_distinct_pairs_checked"]
    assert any(pair["same_object"] for pair in aliases["nonfalse_pairs"])
    before = store.total_bytes
    again = observer.Snapshot(store).lightcurve(curve)
    assert snapshot.signature(again) == snapshot.signature(observed)
    assert store.total_bytes == before, "complete identical typed payloads should reuse blobs"


def observed_path():
    value = os.environ.get("RASTROPY_BENCHMARK_KEPLER")
    if value is None:
        pytest.skip("Root must supply the exact observed FITS for the complete recipe tests")
    path = Path(value)
    assert path.stat().st_size == 1457280 and snapshot.sha(path) == protocol.KEPLER_SHA
    return path


@pytest.mark.parametrize("case", protocol.CASES)
def test_actual_full_observed_compound_route_matches_genuine_bin(case, tmp_path):
    path = observed_path()
    np = pytest.importorskip("numpy")
    lk = pytest.importorskip("lightkurve")
    from astropy import units as u
    from astropy.table.index import SlicedIndex
    from astropy.timeseries import downsample

    import rastropy

    curve = lk.read(path)
    assert len(curve) == 14242 and curve.colnames == protocol.INPUT_COLUMNS
    bound = curve.bin
    original, code = downsample.aggregate_downsample, downsample.aggregate_downsample.__code__
    replace = SlicedIndex.replace_rows
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    before = observer.Snapshot(store).lightcurve(curve)
    reference = protocol.invoke(bound, case, u)
    state = {"owner": None}
    candidate = protocol.candidate(bound, case, u, rastropy.accelerate_binning_pipeline, state)
    assert downsample.aggregate_downsample is original and original.__code__ is code
    assert SlicedIndex.replace_rows is replace
    actual = state["owner"].snapshot()
    protocol.reach(actual, case)
    assert [row["reducer"] for row in actual["records"]] == [
        "original_nanmean_reduceat",
        "lightkurve_rmse",
    ]
    assert snapshot.signature(observer.Snapshot(store).lightcurve(candidate)) == snapshot.signature(
        observer.Snapshot(store).lightcurve(reference)
    )
    assert snapshot.signature(observer.Snapshot(store).lightcurve(curve)) == snapshot.signature(
        before
    )


def test_actual_genuine_bin_failure_retains_owner_and_restores_function():
    np = pytest.importorskip("numpy")
    lk = pytest.importorskip("lightkurve")
    from astropy import units as u
    from astropy.time import Time
    from astropy.timeseries import downsample

    import rastropy
    from rastropy import _binning_pipeline

    curve = lk.KeplerLightCurve(
        time=Time([], format="bkjd", scale="tdb"), flux=np.array([]), flux_err=np.array([])
    )
    bound = curve.bin
    original = downsample.aggregate_downsample
    code = original.__code__
    with pytest.raises(Exception) as reference:
        protocol.invoke(bound, "unfolded_default_bin", u)
    state = {"owner": None}
    with pytest.raises(type(reference.value)) as candidate:
        protocol.candidate(
            bound, "unfolded_default_bin", u, rastropy.accelerate_binning_pipeline, state
        )
    assert str(candidate.value) == str(reference.value)
    assert original.__code__ is code and _binning_pipeline._ACTIVE is None
    assert state["owner"] is not None
    value = state["owner"].snapshot()
    assert value["restored"] and not value["active"]
    assert value["counts"].get("reached_workpoints", 0) == 0


def explicit_checkout(tmp_path):
    """A pure pinning fixture; no candidate/native code is ever imported."""
    root = tmp_path / "checkout"
    package = root / "src/rastropy"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("# selected candidate source\n")
    (package / "_native.pure_path_test.so").write_bytes(b"not loaded; pure path fixture")
    (package / "module.py").write_text("# source pin\n")
    return root, package


def test_explicit_source_selection_pins_sources_native_and_detects_drift(tmp_path):
    root, package = explicit_checkout(tmp_path)
    selected = runner.source_selection(root)
    assert selected["root"] == str(root.resolve())
    assert selected["src"] == str(root / "src")
    assert {Path(row["path"]).name for row in selected["pins"]} == {
        "__init__.py",
        "_native.pure_path_test.so",
        "module.py",
    }
    runner.check_pins(selected["pins"])
    (package / "module.py").write_text("# changed after selection\n")
    with pytest.raises(RuntimeError, match="changed"):
        runner.check_pins(selected["pins"])


def test_explicit_source_selection_rejects_unbuilt_and_escaped_packages(tmp_path):
    root, package = explicit_checkout(tmp_path)
    (package / "_native.pure_path_test.so").unlink()
    with pytest.raises(ValueError, match="built release native"):
        runner.source_selection(root)
    foreign = tmp_path / "foreign.so"
    foreign.write_bytes(b"outside selected package")
    (package / "_native.pure_path_test.so").symlink_to(foreign)
    with pytest.raises(ValueError, match="escape"):
        runner.source_selection(root)


def test_explicit_selection_rejects_another_installed_candidate_origin(tmp_path):
    root, package = explicit_checkout(tmp_path)
    selected = runner.source_selection(root)
    modules = {
        key: SimpleNamespace(__file__=str(package / "__init__.py")) for key in protocol.MODULE_NAMES
    }
    runner.check_candidate_origins(modules, selected)
    foreign = tmp_path / "another-install/rastropy/_native.so"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"foreign installation; not loaded")
    modules["native"] = SimpleNamespace(__file__=str(foreign))
    with pytest.raises(runner.Unsupported, match="outside explicit pinned source"):
        runner.check_candidate_origins(modules, selected)
