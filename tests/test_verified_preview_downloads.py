"""Provenance and dispatch checks for both c4cadf2 previews. Offline, no wheel execution."""

import itertools
import json
from copy import deepcopy
from urllib.parse import unquote, urldefrag

import pytest
from packaging.requirements import Requirement

from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.doctor_check import downloads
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
    readme = (c.ROOT / "docs/guide/setup.md").read_text()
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


@pytest.fixture(scope="module")
def installed():
    return downloads.read()


def test_published_downloads():
    # Read the checked-in inventory directly so a missing job is a failure.
    raw = (downloads.HERE / "index.json").read_bytes()
    assert c.digest(raw) == downloads.INDEX
    assert len(json.loads(raw)) == 6


def test_download_tables_and_external_metric(installed):
    jobs, rows, grids, wise = installed
    assert len(rows) == 18
    assert (c.HERE / "DOWNLOADS.md").read_text() == downloads.page(*installed)
    assert (c.HERE / "downloads.csv").read_bytes() == downloads.table(jobs, rows)
    assert len({r["result"]["file"] for r in wise.values()}) == 3
    assert len({r["result"]["edges"] for r in wise.values()}) == 1
    assert len({r["boundaries"] for r in rows.values()}) == 1
    assert {r["python"] for r in rows.values() if "stock" in r} == {"3.12"}
    for h in downloads.ARCHES:
        result = grids[h]
        assert result["decision"]["selected"] == "long"
        match = result["decision"]["labels"]["keller"]
        assert not match["direct"] and 4.19 < match["steps"][0] < 4.20
        assert result["bands"]["long"]["inside"] == 16
        assert result["bands"]["short"]["inside"] == 57


@pytest.mark.parametrize("corruption", ["missing", "duplicate", "abi", "revision", "name", "job"])
def test_download_identity(corruption, installed):
    jobs = deepcopy(installed[0])
    name, other = list(jobs)[:2]
    if corruption == "missing":
        del jobs[name]
    elif corruption == "duplicate":
        jobs[name]["archive"] = jobs[other]["archive"]
    elif corruption == "abi":
        jobs[name]["files"]["3.14.json"] = jobs[name]["files"].pop("3.12.json")
    else:
        jobs[name][corruption] = True
    with pytest.raises(ValueError):
        downloads.validate_index(jobs)


@pytest.mark.parametrize(
    "path,value",
    [
        (("installation", "origin"), "local.whl"),
        (("installation", "installed"), 175),
        (("installation", "downloaded"), "1" * 64),
        (("reference",), "2" * 64),
        (("disabled", "native_sha256"), "3" * 64),
        (("native",), "4" * 64),
        (("enabled", "probes", 0, "backend"), "astropy"),
        (("dispatch", 0, "calls"), 0),
        (("warnings",), [["UserWarning", "discarded"]]),
        (("boundaries",), "5" * 64),
        (("infrared", "result", "file"), "6" * 64),
        (("stock", "science", "bands", "long", "winner"), 0),
        (("rust", "science", "bands", "long", "sha256", "mask"), "7" * 64),
        (("rust", "routes", "short"), [0, 1, 1, True]),
        (("stock", "native"), "8" * 64),
    ],
)
def test_modified_reports_even_with_new_checksum(installed, path, value):
    doc = deepcopy(installed[1][7, "x86", "3.12"])
    target = doc
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    raw = downloads.canonical(doc) + b"\n"
    with pytest.raises(ValueError):
        downloads.installation(raw, 7, "ubuntu-24.04", "3.12", *c.read(7)["x86312"], c.digest(raw))


def test_known_build_difference_cannot_excuse_drifts_elsewhere(installed):
    path = c.HERE / "8/x86311-science.json"
    before = json.loads(path.read_bytes())["infrared"]
    after = installed[1][8, "x86", "3.11"]["infrared"]
    downloads.reconcile("x86311", before, after)
    with pytest.raises(ValueError, match="known build"):
        downloads.reconcile("missing", before, before)
    with pytest.raises(ValueError, match="build-time"):
        downloads.reconcile("x86312", before, after)
    with pytest.raises(ValueError, match="conversion"):
        downloads.reconcile("x86311", after, before)
    with pytest.raises(ValueError, match="selection"):
        downloads.reconcile("x86311", before, dict(after, selection="0" * 64))


def test_compare_requires_complete_matrix_and_unchanged_winning_windows(installed):
    docs = deepcopy(installed[1])
    del docs[7, "apple", "3.13"]
    with pytest.raises(ValueError, match="matrix"):
        downloads.compare(docs)
    docs = deepcopy(installed[1])
    for v in (7, 8):
        for solver in ("stock", "rust"):
            docs[v, "x86", "3.12"][solver]["science"]["bands"]["long"]["sha256"]["mask"] = "0" * 64
    with pytest.raises(ValueError, match="BLS differences"):
        downloads.compare(docs)
