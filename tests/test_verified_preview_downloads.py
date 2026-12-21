"""Provenance and dispatch checks for both c4cadf2 previews. Offline, no wheel execution."""

import itertools
import json
from copy import deepcopy
from urllib.parse import unquote, urldefrag

import pytest
from packaging.requirements import Requirement

from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.doctor_check import records as tables


def test_verification_tables_match_the_complete_reports():
    assert (c.HERE / "README.md").read_text() == tables.page()


@pytest.fixture(scope="module", params=(7, 8))
def release(request):
    edition = request.param
    return edition, c.read(edition)


def test_public_assets_and_checks(release):
    edition, records = release
    tag = c.TAGS[edition]
    page = (c.ROOT / "docs/wheels.md").read_text()
    readme = (c.ROOT / "README.md").read_text()
    requirement = f"{c.REPO}/releases/download/{tag}/timeseries.txt"
    assert f"uv pip install --only-binary :all: -r {requirement}" in page
    if edition == 7:
        assert f"uv pip install --only-binary :all: -r {requirement}" in readme
    assert "rastropy doctor --probe" in readme and c.REVISION in readme
    assert len(records) == 9
    for stem, (wheel, record) in records.items():
        assert c.key(wheel["host"], wheel["python"]) == stem
        assert wheel["native"] == record["disabled"]["native_sha256"]
        assert wheel["installed"] == (176 if edition == 7 else 19)
        assert [x["backend"] for x in record["enabled"]["probes"]] == [
            "rust",
            "astropy",
            "rust",
            "rust",
            "astropy",
        ]
        assert all(x["backend"] != "rust" for x in record["disabled"]["probes"])
        for k in ("weighted", "unweighted"):
            assert record[k]["compared"] + record[k]["no_fit"] == 172808
            assert record[k]["cases"] == 8192
        assert unquote(urldefrag(wheel["url"]).url).endswith("/" + wheel["name"])


@pytest.mark.parametrize(
    "system,machine",
    list(itertools.product(("linux", "darwin", "win32"), ("x86_64", "arm64", "aarch64", "AMD64"))),
)
def test_conditional_requirements(release, system, machine):
    edition, records = release
    base = c.ROOT / "docs/releases" / c.TAGS[edition]
    items = [
        Requirement(line)
        for line in (base / "timeseries.txt").read_text().splitlines()
        if not line.startswith("#")
    ]
    assert len(items) == 9
    host = {
        ("linux", "x86_64"): "ubuntu-24.04",
        ("linux", "aarch64"): "ubuntu-24.04-arm",
        ("darwin", "arm64"): "macos-15",
    }.get((system, machine))
    for py in ("3.10", "3.11", "3.12", "3.13", "3.14"):
        env = dict(sys_platform=system, platform_machine=machine, python_version=py)
        selected = [q for q in items if q.marker.evaluate(env)]
        if host and py in c.PYTHONS:
            (req,) = selected
            assert req.name == "rastropy" and req.extras == {"timeseries"}
            assert req.url == records[c.key(host, py)][0]["url"]
        else:
            assert not selected


@pytest.mark.parametrize(
    "field,value",
    [
        ("revision", "0" * 40),
        ("run", -1),
        ("installed", 0),
        ("passed", 1501),
        ("id", True),
        ("host", "ubuntu-24.04-arm"),
        ("sha", "0" * 64),
        ("native", "0" * 64),
        ("url", "bad"),
    ],
)
def test_invalid_installation_provenance(release, field, value):
    edition, records = release
    wheel, _ = records["x86312"]
    folder = c.HERE / str(edition)
    raw = (folder / "x86312.json").read_bytes()
    science = (folder / "x86312-science.json").read_bytes() if edition == 8 else None
    with pytest.raises(ValueError):
        c.validate(edition, {**wheel, field: value}, raw, science)


@pytest.mark.parametrize(
    "part,field,value",
    [
        ("enabled", "edition", "ambiguous"),
        ("disabled", "platform", "Linux unknown"),
        ("weighted", "trials", 173000),
        ("weighted", "seed", 0),
        ("unweighted", "delegated", 0),
        ("unweighted", "no_fit", 0),
        ("build", "fast_math", True),
    ],
)
def test_resealed_but_invalid_job(release, part, field, value):
    edition, records = release
    wheel, data = records["arm313"]
    altered = deepcopy(data)
    altered[part][field] = value
    raw = json.dumps(altered).encode()
    science = (c.HERE / "8/arm313-science.json").read_bytes() if edition == 8 else None
    with pytest.raises(ValueError):
        c.validate(edition, {**wheel, "routes": c.digest(raw)}, raw, science)


@pytest.mark.parametrize(
    "disabled,index,key,value",
    [
        (False, 0, "backend", "astropy"),
        (False, 1, "backend", "rust"),
        (False, 3, "matched", False),
        (False, 4, "reason", ""),
        (True, 1, "expected", "rust"),
        (True, 2, "restored", False),
        (True, 4, "status", "passed"),
    ],
)
def test_preserve_fallback_contract(release, disabled, index, key, value):
    _, records = release
    _, data = records["apple311"]
    probes = deepcopy(data["disabled" if disabled else "enabled"])
    probes["probes"][index][key] = value
    with pytest.raises(ValueError):
        c.routes(probes, disabled)
