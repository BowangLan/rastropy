"""Match the published binaries, doctor probes, answers and demo files to the build jobs."""

import argparse
import json
import re
from pathlib import Path

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.demo_local import download, release, results
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest

REVISION = "b4df5feccf20ed6810a41db49351a9b59db198c6"
RUN = 50839543044
JOBS = {
    "demo-7-ubuntu-24.04": 156907761739,
    "demo-7-ubuntu-24.04-arm": 156907761788,
    "demo-7-macos-15": 156953831827,
    "demo-8-ubuntu-24.04": 156907761868,
    "demo-8-ubuntu-24.04-arm": 156907761119,
    "demo-8-macos-15": 156907761513,
}
FOLDER = c.HERE / "public"
INDEX = "d5d1124c456e4c00407ec84d538feb57eebcfcb171967b3e0ee80152e3353330"


def origin(item):
    name = item["name"]
    require(name in JOBS and item["job"] == JOBS[name], "download job")
    require(item["revision"] == REVISION and item["run"] == RUN, "download source")
    require(type(item["artifact"]) is int and item["artifact"] > 0, "artifact number")
    require(set(item["files"]) == {p + ".json" for p in c.base.PYTHONS}, "three installations")
    for checksum in [item["archive"], *item["files"].values()]:
        require(re.fullmatch("[0-9a-f]{64}", checksum), "archive checksum")


def registry(index):
    require(set(index) == set(JOBS), "two editions on all three platforms")
    for name, item in index.items():
        require(name == item["name"], "artifact name")
        origin(item)
    for field in ("artifact", "archive", "job"):
        require(len({item[field] for item in index.values()}) == 6, "separate " + field)
    require(len({h for item in index.values() for h in item["files"].values()}) == 18, "18 reports")


def verify(job, folder, builds):
    origin(job)
    _, ed, host = job["name"].split("-", 2)
    edition = int(ed)
    reports = {}
    for py in c.base.PYTHONS:
        key = c.stem(edition, host, py)
        raw = (folder / (py + ".json")).read_bytes()
        require(digest(raw) == job["files"][py + ".json"], "individual record")
        doc = json.loads(raw)
        require(raw == canonical(doc) + b"\n", "original encoding")
        row = builds[edition][key]
        require(row[0]["host"] == host and row[0]["python"] == py, "matched job")
        verified = download.check(doc, edition, row)
        require(
            set(doc["installation"]) == {"origin", "downloaded", "installed"}
            and type(doc["installation"]["installed"]) is int,
            "installation fields",
        )
        require(
            doc["disabled"]["versions"]["python"] == verified["machine"]["python"],
            "same interpreter with acceleration disabled",
        )
        reports[key] = verified
    return reports


def read(builds=None):
    if builds is None:
        builds = release.read()
    raw = (FOLDER / "records.json").read_bytes()
    require(digest(raw) == INDEX, "download registry")
    index = json.loads(raw)
    registry(index)
    rows, reports = [], {}
    for name in JOBS:
        item = index[name]
        answers = verify(item, FOLDER / name, builds)
        reports.update(answers)
        edition = int(name.split("-")[1])
        for key, data in answers.items():
            rows.extend(results.measurements(key, item["job"], data, builds[edition][key][0]))
    require(len(reports) == 18 and len(rows) == 72, "all methods and clocks")
    return reports, rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path)
    args = cli.parse_args()
    if args.folder:
        index = json.loads((args.folder / "origin.json").read_bytes())
        docs = verify(index, args.folder, release.read())
    else:
        docs = read()[0]
    for key, report in docs.items():
        print(key, *(item["summary"]["cpu"]["status"] for item in report["methods"].values()))
