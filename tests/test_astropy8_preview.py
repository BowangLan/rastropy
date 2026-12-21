"""Offline checks for the two-scope build and its reference selection."""

import ast
import hashlib
import json
import tomllib
from pathlib import Path

import astropy
import pytest

import rastropy
from docs.benchmarks.astropy8_replay import audit
from rastropy import _timeseries_checks as checks
from scripts.astropy8 import stage


@pytest.fixture(scope="module")
def index():
    raw = audit.INDEX.read_bytes()
    expected = "35e3099d27846f6dca6133bdfcbdf557cd1a33b0e54dfabbda477e33008e2c27"
    assert hashlib.sha256(raw).hexdigest() == expected
    return json.loads(raw)


def test_build_selects_reference_not_installed_version(monkeypatch):
    assert not checks.PREVIEW8 and rastropy._TIMESERIES_REFERENCE == "7.2.4"
    monkeypatch.setattr(astropy, "__version__", "8.0.3")
    assert checks.runtime_issue() == "requires Astropy 7.2.4"


def test_published_reference_section_and_module_pins(index):
    shared = audit.check(index)
    assert shared["astropy/stats/bayesian_blocks.py"] == checks._BLOCKS8
    for name, sha in checks._BLS_SOURCE8.items():
        assert shared[audit.BASE + name + ".py"] == sha
    assert checks._X86_BLS8 == index["8.0.3"][audit.TARGETS[0]]["binary"]
    for i, os in ((1, "linux"), (2, "darwin")):
        assert checks._ARM_BLS[os] == index["7.2.4"][audit.TARGETS[i]]["binary"]
    for v in audit.VERSIONS:
        for k, item in index[v].items():
            assert item["name"].startswith(f"astropy-{v}-cp311-abi3-{k}")
            assert item["url"].startswith("https://files.pythonhosted.org/packages/")
            assert item["url"].endswith("/" + item["name"])
            assert len(bytes.fromhex(item["sha256"])) == 32
    assert [t["code_bytes"] for t in index["8.0.3"].values()] == [41319, 38344, 31184]


@pytest.mark.parametrize("field", ["text", "code_bytes", "sources", "binary", "c_source"])
def test_audit_rejects_inconsistent_results(index, field):
    corrupted = json.loads(json.dumps(index))
    item = corrupted["8.0.3"][audit.TARGETS[1]]
    if field in ("binary", "c_source"):
        item[field] = corrupted["7.2.4"][audit.TARGETS[1]][field]
    elif field == "sources":
        item[field][audit.SOURCES[0]] = "1" * 64
    else:
        item[field] = 0
    with pytest.raises(ValueError):
        audit.check(corrupted)


def test_audit_never_uses_an_unverified_download(tmp_path, index):
    item = index["8.0.3"][audit.TARGETS[0]]
    path = tmp_path / item["name"]
    path.write_bytes(b"truncated")
    with pytest.raises(ValueError, match="digest"):
        audit.download(tmp_path, item)
    with pytest.raises(ValueError, match="source"):
        audit.download(tmp_path, item | {"url": "http://example.com/" + path.name})
    with pytest.raises(ValueError, match="filename"):
        audit.download(tmp_path, item | {"name": "../" + path.name})


def definitions(path):
    tree = ast.parse(path.read_text())
    return {n.name: ast.dump(n) for n in tree.body if isinstance(n, ast.FunctionDef)}


def test_stage_has_only_two_existing_scopes_and_the_same_rust(tmp_path):
    root = stage.stage(tmp_path / "preview")
    with pytest.raises(FileExistsError):
        stage.stage(root)
    manifest = tomllib.loads((root / "pyproject.toml").read_text())
    project = manifest["project"]
    assert project["version"] == "0.13.0+astropy8" and project["name"] == "rastropy"
    assert "astropy==8.0.3" in project["dependencies"]
    full = tomllib.loads((stage.ROOT / "pyproject.toml").read_text())["project"]
    assert "astropy>=7.2,<8" in full["dependencies"]
    assert (
        tomllib.loads((root / "Cargo.toml").read_text())["package"]["version"] == project["version"]
    )
    for source in (stage.ROOT / "rust").rglob("*.rs"):
        target = root / source.relative_to(stage.ROOT)
        assert source.read_bytes() == target.read_bytes()
    src = Path("src/rastropy")
    for name in stage.PYTHON:
        assert (stage.ROOT / src / name).read_bytes() == (root / src / name).read_bytes()
    names = {p.relative_to(root / src).as_posix() for p in (root / src).rglob("*.py")}
    assert names == set(stage.PYTHON) | {"__init__.py", "stats/__init__.py"}
    functions = definitions(stage.ROOT / src / "__init__.py")
    expected = (*stage.EXPORTS, "__getattr__", "__dir__")
    assert definitions(root / src / "__init__.py") == {n: functions[n] for n in expected}
    ast.parse((root / src / "stats/__init__.py").read_text())
