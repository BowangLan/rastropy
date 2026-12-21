"""Replay the acceptance tests and rebuild whole rounds from the unedited journals."""

import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from docs.benchmarks.astropy8_cost import study, worker
from docs.benchmarks.astropy8_replay import catalog, probe, public
from docs.benchmarks.development275.schedule import ROOT, require, sha

HERE = study.HERE
REVISION = "bbc9e4f602ef00c17d73f287f457ffd6c625b9e0"
SOURCES = "a7190bdd42a50128e0a935f7a0fb75529b1074a84c4e7be593236cbb722c4147"
RUN = 50726042084
JOBS = {"x86": 156529012738, "arm": 156529012987, "apple": 156529013122}
INVENTORY = "6b1dd9003cfb48b329a3fd6b529b7d933e44e88bc401cfbaf9c954c760da79b6"
FILES = (
    *(f"{version}/{f}" for version in catalog.PYTHONS for f in ("predictions.csv", "public.json")),
    "infrared/inputs.json",
    "infrared/output00.csv",
    "infrared/journal.jsonl",
    "j1637/journal.jsonl",
)
BLS7 = {
    "x86": "00478b614de035aa7e77cd8724752c8220a6d4618deb92b491aecaa0b52623ea",
    "arm": "44943583426150101ac3b32835ecc90561d0b0a719c9fd8ba1052a7f1d35fed6",
    "apple": "44943583426150101ac3b32835ecc90561d0b0a719c9fd8ba1052a7f1d35fed6",
}
COLUMNS = ("parent", "visits", "passes", "first", "last", "peak_w1", "peak_w2", "score", "date")


def sources(git=False):
    files = study.manifest()
    require(len(files) == 49 and study.digest(files) == SOURCES, "timing inputs")
    if git:
        entries = subprocess.check_output(
            ["git", "ls-tree", "-r", REVISION, "--", *files], cwd=ROOT, text=True
        ).splitlines()
        blobs = {line.split("\t")[1]: line.split()[2] for line in entries}
        hashes = subprocess.check_output(
            ["git", "hash-object", "--no-filters", *files], cwd=ROOT, text=True
        ).splitlines()
        require(blobs == dict(zip(files, hashes, strict=True)), "recorded revision")
    return files


def stamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() == timedelta(0), "UTC")
    return parsed


def canonical(raw):
    obj = json.loads(raw)
    require(study.canonical(obj) == raw, "unique keys and canonical encoding")
    return obj


def predictions(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("ascii")))
    require(reader.fieldnames == list(COLUMNS), "output columns")
    rows = list(reader)
    require(len(rows) == len({r["parent"] for r in rows}) == 823, "output parents")
    for row in rows:
        require(list(row) == list(COLUMNS) and None not in row.values(), "missing column")
        require(row["passes"] in ("0", "1") and int(row["visits"]) >= 0, "candidate state")
        values = [row[k] for k in COLUMNS[3:]]
        # The variability cut and the existence of an excess in both
        # bands are separate observables. A variable source can lack a peak.
        if int(row["visits"]) < 2:
            require(row["passes"] == "0" and not any(values), "too few visits")
        if any(values):
            require(all(v and math.isfinite(float(v)) for v in values), "candidate values")
            require(float(row["first"]) < float(row["last"]), "candidate interval")
            a, b = float(row["peak_w1"]), float(row["peak_w2"])
            require(float(row["first"]) <= min(a, b) <= max(a, b) <= float(row["last"]), "peaks")
            require(float(row["date"]) == (a + b) * 0.5, "mean date")
    return rows


def installation(label, folder):
    installs = {}
    for version in catalog.PYTHONS:
        directory = folder / version
        (wheel,) = [
            w
            for w in catalog.catalog()
            if w["python"] == version and catalog.HOSTS[w["host"]][0] == label
        ]
        doc = canonical((directory / "public.json").read_bytes())
        public.compare(wheel, doc)
        path = directory / "predictions.csv"
        require(sha(path) == doc["predictions"], "CSV digest")
        installs[version] = (doc["probe"], predictions(path.read_bytes()))
    return installs


def header(h, label, job, metadata, inputs):
    require(h["practice"] is False and h["job"] == job, "workload")
    require((h["revision"], h["run"], h["attempt"]) == (REVISION, str(RUN), "1"), "build job")
    require(h["sources"] == inputs and h["plan"] == study.plan(), "sources and order")
    host = h["host"]
    study.check_environment(host)
    require(host["label"] == label and host["system"] == metadata["system"], "comparison host")
    require(host["machine"] == metadata["machine"], "architecture")
    require(metadata["versions"]["python"] == host["versions"][0], "installed interpreter")
    target = probe.ARCH[host["system"], host["machine"]]
    index = json.loads(probe.audit.INDEX.read_bytes())[study.AP][target]
    require(set(host["modules"]) == set(worker.MODULES), "loaded modules")
    for key in worker.MODULES[:3]:
        require(host["modules"][key] == index["sources"][key.replace(".", "/") + ".py"], key)
    require(host["modules"][worker.MODULES[3]] == metadata["binary"], "BLS implementation")
    require(h["engine"] == dict(native=metadata["engine"], build=metadata["build"]), "binary")
    wheel = dict(name=metadata["wheel"], sha=metadata["wheel_sha256"], installed=18)
    require(h["wheel"] == wheel, "installed wheel")


def visits(raw, label, job, metadata, inputs):
    """Verify order, clocks, lineage and outputs even if the outer checksum is unavailable."""
    lines = raw.splitlines(keepends=True)
    require(len(lines) == 39, "36 visits plus header, outputs and footer")
    head, second, *records, tail = map(canonical, lines)
    header(head, label, job, metadata, inputs)
    require(set(second) == {"science"}, "results")
    result = second["science"]
    study.check_result(job, result)
    fingerprint = study.digest(result)
    require(tail["prefix"] == hashlib.sha256(b"".join(lines[:-1])).hexdigest(), "journal checksum")
    require(tail["visits"] == len({r["pid"] for r in records}) == 36, "independent workers")
    last = stamp(head["started"])
    rounds = []
    for i, order in enumerate(study.plan()):
        row = {}
        for j, arm in enumerate(order):
            serial = 4 * i + j
            r = records[serial]
            study.check_visit(r, job, arm, head["host"], head["engine"])
            require(r["serial"] == serial and r["science"] == fingerprint, "position and output")
            begin, end = stamp(r["start"]), stamp(r["end"])
            require(last <= begin < end, "sequential visits")
            require(r["wall"] <= (end - begin).total_seconds() * 1e9 + 1000, "clock enclosure")
            last = end
            row[arm] = r
        rounds.append(row)
    require(last <= stamp(tail["completed"]), "journal completion")
    return dict(header=head, result=result, warmup=rounds[0], rounds=rounds[1:], tail=tail)


def survey(folder, metadata, rows, record):
    inputs = canonical((folder / "inputs.json").read_bytes())
    summary = {k: v for k, v in inputs.items() if k not in ("parents", "lengths")}
    summary.update(n=len(inputs["parents"]), identity=study.digest(inputs))
    require(record["inputs"] == summary, "survey input file")
    for key in ("exposures", "selection"):
        require(metadata["infrared"][key] == summary[key], key)
    require(metadata["infrared"]["sample"] == summary["sizes"], "selected counts")
    require(record["outputs"] == metadata["infrared"]["result"], "same-host infrared values")
    path = folder / "output00.csv"
    require(sha(path) == record["outputs"]["file"], "timed CSV")
    require(rows == predictions(path.read_bytes()), "all timed predictions")
    require([int(r["parent"]) for r in rows] == inputs["parents"], "source order")
    require([int(r["visits"]) for r in rows] == inputs["lengths"], "all visit counts")
    require(sum(n >= 2 for n in inputs["lengths"]) == 805, "eligible targets")


def check(label, folder, inputs):
    installs = installation(label, folder)
    metadata, rows = installs["3.12"]
    jobs = {
        name: visits((folder / name / "journal.jsonl").read_bytes(), label, name, metadata, inputs)
        for name in study.SCENARIOS
    }
    ir = jobs["infrared"]
    bls = jobs["j1637"]
    require(ir["header"]["host"] == bls["header"]["host"], "hardware consistency")
    require(stamp(ir["tail"]["completed"]) <= stamp(bls["header"]["started"]), "job order")
    survey(folder / "infrared", metadata, rows, ir["result"])
    # A separate empirical comparison with the previous Astropy reference.
    # No timing observations or implementations from that run are used.
    b = bls["result"]
    require(study.digest(b) == BLS7[label], "same target's recorded Astropy 7 periodogram")
    return dict(jobs=jobs, installs=installs)


def load(*, git=False):
    inputs = sources(git)
    manifest = HERE / "downloads.json"
    require(sha(manifest) == INVENTORY, "measurement archive index")
    index = json.loads(manifest.read_bytes())
    require(set(index) == set(JOBS), "native jobs")
    data = {}
    for label, identifier in JOBS.items():
        entry = index[label]
        require(entry["job"] == identifier and entry["run"] == RUN, "workflow")
        require(set(entry["files"]) == set(FILES), "results inventory")
        folder = HERE / label
        for name in FILES:
            require(sha(folder / name) == entry["files"][name], f"raw artifact {label}/{name}")
        data[label] = check(label, folder, inputs)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="compare the timing revision")
    cli.add_argument("--host", choices=tuple(JOBS), help="check a single archive")
    cli.add_argument("--folder", type=Path)
    args = cli.parse_args()
    if args.host:
        doc = check(args.host, args.folder or HERE / args.host, sources(args.git))
        print(args.host, doc["jobs"]["j1637"]["header"]["host"]["cpu"])
    else:
        require(args.folder is None, "use --host for individual jobs")
        for label, doc in load(git=args.git).items():
            print(label, doc["jobs"]["j1637"]["header"]["host"]["cpu"])
