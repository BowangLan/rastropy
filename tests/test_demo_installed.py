"""Validate the paired measurements from a public download and its build machine."""

import csv
import io
import json
from copy import deepcopy

import pytest

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import download, installed, matrix, release, repeat, results


@pytest.fixture(scope="module")
def jobs():
    return json.loads((installed.FOLDER / "records.json").read_bytes())


@pytest.fixture(scope="module")
def builds():
    return release.read()


@pytest.fixture(scope="module")
def public(builds):
    return installed.read(builds)


def test_every_fresh_result_links_to_its_own_job_and_wheel(jobs, builds, public):
    by_id, rows = public
    before = {k: d for edition in builds.values() for k, (_, _, d) in edition.items()}
    assert set(before) == set(by_id) and len(by_id) == 18
    assert len({(r["install"], r["method"], r["clock"]) for r in rows}) == 72
    raw = results.timeline(rows)
    assert (installed.FOLDER / "results.csv").read_bytes() == raw
    page = (c.HERE / "installations.html").read_text()
    assert '<option value="public">Fresh install</option>' in page
    for row in csv.DictReader(io.StringIO(raw.decode())):
        key, method, clock = (row[k] for k in ("install", "method", "clock"))
        entry = next(e[key][0] for e in builds.values() if key in e)
        job = jobs[f"demo-{entry['edition']}-{entry['host']}"]
        assert int(row["job"]) == job["job"] != entry["id"]
        assert row["python"] == entry["python"]
        result = by_id[key]["methods"][method]
        assert result["answer"] == before[key]["methods"][method]["answer"]
        assert int(row["visits"]) == len(result["visits"]) == (128 if method == "blocks" else 32)
        summary = result["summary"][clock]
        assert row["status"] == summary["status"]
        for arm, value in summary["ms"].items():
            assert float(row[arm + "_ms"]) == value
        ratio = [row[k] for k in ("speedup", "low", "high")]
        if summary["ratio"]:
            assert list(map(float, ratio)) == summary["ratio"]
        else:
            assert ratio == [""] * 3
        if method == "blocks" and clock == "cpu":
            for suffix, part in zip(("", "-notes"), matrix.split(by_id[key])[1], strict=True):
                assert f'<template id="public-{key}{suffix}">{part}</template>' in page
    for method in ("blocks", "eclipse"):
        for clock in results.CLOCKS:
            x, y, common, lost, gained, neither = repeat.compare(before, by_id, method, clock)
            assert x == common + lost and y == common + gained
            assert common + lost + gained + neither == 18


@pytest.mark.parametrize("tamper", ["name", "archive", "job", "artifact", "record", "platform"])
def test_incomplete_or_duplicated_public_records_rejected(jobs, tamper):
    doc = deepcopy(jobs)
    first, second, *_ = doc
    if tamper == "name":
        doc[first]["name"] = second
    elif tamper == "platform":
        doc.pop(first)
    elif tamper == "record":
        doc[first]["files"]["3.11.json"] = doc[second]["files"]["3.11.json"]
    else:
        doc[first][tamper] = doc[second][tamper]
    with pytest.raises(ValueError):
        installed.registry(doc)


@pytest.mark.parametrize(
    "mutate,reason",
    [
        (lambda d: d.update(tag="unknown"), "release"),
        (lambda d: d.update(reference="0" * 64), "Astropy extension"),
        (lambda d: d["installation"].update(origin="invalid"), "wheel identity"),
        (lambda d: d["installation"].update(downloaded="0" * 64), "wheel identity"),
        (lambda d: d["installation"].update(installed=0), "wheel identity"),
        (lambda d: d["demo"].update(statuses=[3, 0]), "exit codes"),
        (lambda d: d["fallback"].update(statuses=[0, 0]), "exit codes"),
        (lambda d: d["fallback"].update(chart=d["demo"]["chart"]), "HTML chart"),
        (lambda d: d["demo"].update(chart=d["fallback"]["chart"]), "HTML chart"),
        (
            lambda d: d["demo"]["data"]["methods"]["blocks"]["route"].update(backend="astropy"),
            "Rust route",
        ),
        (
            lambda d: d["demo"]["data"]["methods"]["eclipse"]["answer"].update(winner=-1),
            "reference fit",
        ),
        (
            lambda d: d["fallback"]["data"]["methods"]["eclipse"]["visits"].append({}),
            "no acceleration",
        ),
        (
            lambda d: d["demo"]["data"]["methods"]["blocks"]["summary"]["cpu"].update(status="x"),
            "paired statistics",
        ),
    ],
)
def test_changed_installation_answer_or_exit_status_rejected(builds, mutate, reason):
    host = "ubuntu-24.04"
    file = installed.FOLDER / ("demo-7-" + host) / "3.12.json"
    doc = json.loads(file.read_bytes())
    mutate(doc)
    with pytest.raises(ValueError, match=reason):
        download.check(doc, 7, builds[7][c.stem(7, host, "3.12")])
