"""Publication and parity checks for the two downloads with the balanced demo."""

import csv
import io
import json
import platform
import xml.etree.ElementTree as ET
from copy import deepcopy
from itertools import product
from urllib.parse import urldefrag

import pytest
from packaging.requirements import Requirement

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import graphic, matrix, release, report, results
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module")
def builds():
    return release.read()


@pytest.fixture(scope="module")
def observations(builds):
    return {k: data for entries in builds.values() for k, (_, _, data) in entries.items()}


@pytest.mark.parametrize("edition", [7, 8])
def test_asset_digests_installation_coverage_and_direct_selection(builds, edition):
    data = release.assets(edition, builds)
    wheel = builds[edition]
    manifest = json.loads(data["builds.json"])
    assert manifest["revision"] == c.BALANCED.revision
    assert manifest["run"] == c.BALANCED.ids[edition]
    assert manifest["wheels"] == [row for row, _, _ in wheel.values()]
    checks = {n: h for h, n in (s.split() for s in data["SHA256SUMS"].decode().splitlines())}
    assert len(checks) == 11
    for name in ("builds.json", "timeseries.txt"):
        assert checks[name] == digest(data[name])
    requirements = [
        Requirement(line)
        for line in data["timeseries.txt"].decode().splitlines()
        if not line.startswith("#")
    ]
    assert len(wheel) == len(requirements) == 9
    for os, cpu, py in product(
        ("linux", "darwin", "win32"),
        ("x86_64", "arm64", "aarch64", "AMD64"),
        ("3.10", "3.11", "3.12", "3.13", "3.14"),
    ):
        env = dict(sys_platform=os, platform_machine=cpu, python_version=py)
        found = [k for k in requirements if k.marker.evaluate(env)]
        hosts = [
            h
            for h, (_, system, arch, *_) in c.base.HOSTS.items()
            if (system.lower(), arch) == (os, cpu)
        ]
        if not hosts or py not in c.base.PYTHONS:
            assert found == []
            continue
        (req,) = found
        entry, routes, data = wheel[c.stem(edition, hosts[0], py)]
        assert req.name == "rastropy" and req.extras == {"timeseries"}
        assert req.url == entry["url"]
        assert urldefrag(req.url).fragment == "sha256=" + checks[entry["name"]]
        assert entry["installed"] == (179 if edition == 7 else 22)
        assert routes["wheel_sha256"] == checks[entry["name"]]
        assert routes["disabled"]["native_sha256"] == data["machine"]["native"]
        assert sum(q["backend"] == "rust" for q in routes["enabled"]["probes"]) == 3
        assert not any(q["backend"] == "rust" for q in routes["disabled"]["probes"])


def test_two_workloads_all_schedules_and_fresh_stock_comparison(observations):
    assert len(observations) == 18
    original = matrix.observations(c.ORIGINAL)
    for key, data in observations.items():
        expected = {m: v["answer"] for m, v in original[key]["methods"].items()}
        results.check_report(data, 2, expected)
        blocks, search = (data["methods"][name] for name in ("blocks", "eclipse"))
        assert len(blocks["visits"]) == 128 and len(search["visits"]) == 32
        assert len(blocks["answer"]["edges"]) == 33
        assert search["answer"]["winner"] == 4096
        assert set(search["answer"]["hashes"]) == {
            "period",
            "power",
            "duration",
            "transit_time",
            "depth",
            "depth_err",
            "depth_snr",
            "log_likelihood",
            "mask",
        }
        for clock in ("cpu", "wall"):
            info = results.prior(blocks["visits"], 2, clock)
            assert info["after_rust_groups"] == info["after_astropy_groups"] == 32


def test_reproduce_timing_files_and_arm_rounding():
    if platform.machine() != "x86_64":
        pytest.skip("local reference for the center reconstruction is x86-64")
    artifacts = results.artifacts(c.BALANCED)
    for name, raw in artifacts.items():
        assert (c.HERE / name).read_bytes() == raw
    assert artifacts["v2/rounding.json"] == (c.ORIGINAL.folder / "rounding.json").read_bytes()
    entries = list(csv.DictReader(io.StringIO(artifacts["v2/results.csv"].decode())))
    assert len(entries) == 72
    assert len({(r["install"], r["method"], r["clock"]) for r in entries}) == len(entries)
    for entry in entries:
        assert (entry["speedup"] == "") == (entry["status"] == "noisy")
        assert float(entry["astropy_ms"]) > 0 and float(entry["rastropy_ms"]) > 0


def test_each_panel_links_to_the_actual_measured_installation(builds, observations):
    files = report.artifacts()
    for path, raw in files.items():
        assert (c.HERE / path).read_bytes() == raw
    page = files["installations.html"].decode()
    assert "%%" not in page and page.count("<select ") == 4
    assert page.count("<template ") == 2 * 3 * 18
    for platform_id, title in graphic.LABELS.items():
        assert f'<option value="{platform_id}">{title}</option>' in page
    for edition, entries in builds.items():
        for key, (row, _, data) in entries.items():
            assert f'<template id="build-{key}">' in page
            assert f'<template id="public-{key}">' in page
            assert f'<template id="public-{key}-notes">' in page
            assert f'<template id="first-{key}">' in page
            assert f'<template id="build-{key}-notes">' in page
            assert all(fragment in page for fragment in matrix.split(data)[1])
            assert row["edition"] == edition
            assert f"/actions/runs/{row['run']}/job/{row['id']}".encode() in files["v2/README.md"]
    for mobile in (True, False):
        svg = ET.fromstring(graphic.figure(observations, mobile=mobile))
        texts = "".join(svg.itertext())
        for data in observations.values():
            for item in data["methods"].values():
                assert graphic.label(item["summary"]["cpu"]) in texts


@pytest.mark.parametrize("case", ["missing", "swapped", "version", "os", "astropy", "shared"])
def test_wrong_menu_or_unshared_data_is_rejected(observations, case):
    bad = deepcopy(observations)
    k = "v8-apple311"
    if case == "missing":
        bad.pop(k)
    elif case == "swapped":
        bad[k], bad["v8-arm311"] = bad["v8-arm311"], bad[k]
    elif case == "version":
        bad[k]["format"] = 1
    elif case in ("os", "astropy"):
        bad[k]["machine"][case] = "unknown"
    else:
        bad[k]["methods"]["eclipse"]["answer"]["center"] *= 2
    with pytest.raises(ValueError):
        matrix.page({"build": bad})


@pytest.mark.parametrize("field", ["revision", "run", "archive", "installed", "passed", "native"])
def test_wrong_build_even_with_original_binary(builds, field):
    k = "v8-arm313"
    row, _, _ = builds[8][k]
    row = row.copy()
    row[field] = "other" if isinstance(row[field], str) else row[field] + 1
    files = {p.stem: p.read_bytes() for p in (c.BALANCED.folder / k).glob("*.json")}
    with pytest.raises(ValueError):
        c.verify(c.BALANCED, row, files)


@pytest.mark.parametrize("mode", ["timing", "clock", "answer", "arm", "route", "control"])
def test_correct_hash_does_not_certify_altered_observations(builds, mode):
    k = "v7-x86311"
    row, _, data = builds[7][k]
    files = {p.stem: p.read_bytes() for p in (c.BALANCED.folder / k).glob("*.json")}
    altered = deepcopy(data)
    case = altered["methods"]["blocks"]
    if mode == "timing":
        case["visits"].pop()
    elif mode == "clock":
        case["visits"][9]["cpu"] = True
    elif mode == "answer":
        case["answer"]["edges"][0] += 1
    elif mode == "arm":
        case["visits"][6]["arm"] = "changed"
    elif mode == "route":
        case["route"]["backend"] = "astropy"
    else:
        case["summary"]["cpu"]["controls"][0][1] = 7
    files["demo"] = canonical(altered) + b"\n"
    checked = c.verify(c.BALANCED, dict(row, demo=digest(files["demo"])), files)
    original = {name: case["answer"] for name, case in data["methods"].items()}
    with pytest.raises(ValueError):
        results.check_report(checked, 2, original)
