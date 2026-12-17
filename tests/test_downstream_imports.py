"""Cross-check the pinned import inventory without running any downstream modules."""

import json
import subprocess
import sys

import pytest

from benchmarks import downstream_imports as scan


def test_literal_imports_ignore_comments_strings_relative_and_other_prefixes():
    source = """
import astropy.units as u, astropy_helpers
from .astropy import hidden
if False:
    from astropy.io import fits as f
def conditional():
    from astropy.time import Time, TimeDelta
# import astropy.cosmology
value = "from astropy.stats import mad_std"
"""
    assert sorted(scan.imports(source, "sample.py")) == [
        ("astropy.io", "fits", 5),
        ("astropy.time", "Time", 7),
        ("astropy.time", "TimeDelta", 7),
        ("astropy.units", "", 2),
    ]
    with pytest.raises(SyntaxError):
        list(scan.imports("import astropy.", "broken.py"))


def test_no_extra_project_weight_for_duplicate_syntax_or_files():
    forms = [
        dict(module="astropy", member="units", projects=["a", "b"]),
        dict(module="astropy.units", member=None, projects=["b", "a", "c"]),
    ]
    assert scan.incidence(forms) == [
        dict(target="astropy.units", project_count=3, projects=["a", "b", "c"])
    ]


def test_checked_source_rejects_changed_bytes():
    with pytest.raises(ValueError, match="Unexpected bytes"):
        scan.checked(b"changed file", "0" * 64, "example.py")


def test_replacement_only_failure_is_separate_from_missing_reference(monkeypatch):
    def resolve(module, name):
        if module == "rastropy.io" or name == "missing_in_both":
            raise ImportError(name)
        return object()

    monkeypatch.setattr(scan, "resolve", resolve)
    assert scan.compare("astropy.io", "fits")[0] == "replacement_unavailable"
    assert scan.compare("astropy.io", "missing_in_both")[0] == "reference_unavailable"
    assert scan.compare("astropy.time", "Time")[0] == "distinct"


def test_all_available_pinned_imports_resolve_in_fresh_process(tmp_path):
    output = tmp_path / "incidence.json"
    subprocess.run(
        [sys.executable, "-B", "-m", "benchmarks.downstream_imports", "--output", str(output)],
        cwd=scan.DOCS.parent,
        check=True,
    )
    data = json.loads(output.read_bytes())
    assert (data["project_count"], data["file_count"]) == (10, 49)
    assert (data["literal_sites"], data["distinct_targets"]) == (256, 141)
    assert data["resolution_counts"].get("replacement_unavailable", 0) == 0
    # Include each accelerated public replacement explicitly in the
    # inventory, including the two solar-system imports used by Astroplan.
    local = {
        ("astropy", "nddata"),
        ("astropy.nddata", None),
        ("astropy.nddata", "block_replicate"),
        ("astropy.nddata.utils", "overlap_slices"),
        ("astropy.table", "vstack"),
        ("astropy.coordinates", "get_sun"),
        ("astropy.coordinates", "get_body"),
        ("astropy.wcs.utils", None),
        ("astropy.wcs.utils", "pixel_to_pixel"),
    }
    assert data["resolution_counts"]["shared"] + len(local) >= 116
    assert {
        (row["module"], row["member"])
        for row in data["targets"]
        if (
            row["module"].startswith("astropy.nddata")
            or row["module"] == "astropy.wcs.utils"
            or row["member"] in {"nddata", "vstack", "get_sun", "get_body"}
        )
        and row["resolution"] != "shared"
    } == local
    for row in data["targets"]:
        if (row["module"], row["member"]) in local:
            assert row["resolution"] == "distinct"
        if row["resolution"] == "reference_unavailable":
            assert row["module"] in {
                "astropy.cosmology.core",
                "astropy.cosmology.utils",
                "astropy.visualization.wcsaxes",
            }
            assert set(row["errors"]) == {"astropy", "rastropy"}
    units = data["project_incidence"][0]
    assert units["target"] == "astropy.units"
    assert units["project_count"] == len(set(units["projects"])) == 10


def test_public_inventory_matches_pinned_extraction_and_rejects_damage(tmp_path):
    from shutil import copyfile

    root = scan.DOCS / "workflow-evidence"
    for filename in ("profile.json", "source-index.json", "import-sites.json"):
        copyfile(root / filename, tmp_path / filename)
    projects, files, sites = scan.inventory(tmp_path)
    assert (projects, files, sites) == scan.inventory(root)
    assert (len(projects), len(files), sum(map(len, sites.values()))) == (10, 49, 256)
    (tmp_path / "import-sites.json").write_text("{}")
    with pytest.raises(ValueError, match="import-sites.json"):
        scan.inventory(tmp_path)
    (tmp_path / "imaging.source.tar.gz").write_bytes(b"invalid")
    with pytest.raises((FileNotFoundError, ValueError)):
        scan.inventory(tmp_path)
