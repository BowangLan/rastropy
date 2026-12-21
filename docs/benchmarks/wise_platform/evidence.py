"""Authenticate the WISE diagnostic records and compare the published candidate tables."""

import csv
import io
import json
import math
import re
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import catalog, downloads
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.infrared_survey import photometry, sensitivity
from docs.benchmarks.wise_platform import reconstruct, study

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "records"
RUN = 50779383460
REVISION = "f548a89eb083841170b22d7ef4ff1818bf07a5aa"
CHECK = "5c9e563645993faa81c8b44eaa14b05d831d717fe0d81544e8b8428e3d6b8a29"
LAYOUT = {
    "ubuntu-24.04": ("3.11", "3.11-limited", "3.12", "3.12-limited"),
    "ubuntu-24.04-arm": ("3.12",),
    "macos-15": ("3.12",),
}


def validate_job(job, host):
    require(job["run"] == RUN and job["revision"] == REVISION, "run identity")
    require(job["name"] == "flux-" + host, "runner")
    for k in ("job", "artifact"):
        require(type(job[k]) is int and job[k] > 0, "job ID")
    names = ["comparison.json", *(m + ".csv" for m in study.MODES)]
    require(
        set(job["files"]) == {f"{v}/{n}" for v in LAYOUT[host] for n in names}, "archive contents"
    )
    for h in [job["archive"], *job["files"].values()]:
        require(re.fullmatch(r"[0-9a-f]{64}", h), "archive digest")


def identify(identity, wheel, meta, version):
    py, _, mode = version.partition("-")
    require(identity["revision"] == REVISION and identity["run"] == str(RUN), "job revision")
    require(identity["host"] == wheel["host"] and identity["native"] == wheel["native"], "wheel")
    require(identity["machine"] == catalog.HOSTS[wheel["host"]][2], "CPU family")
    require(identity["python"].startswith(py + ".") and py == wheel["python"], "ABI")
    for k in ("numpy", "astropy"):
        require(identity[k] == meta["enabled"]["versions"][k], "library version")
    disabled = photometry.DISABLED if mode == "limited" else None
    require(identity["disabled"] == disabled, "CPU selection")
    kernel = identity["kernel"]
    if kernel is not None:
        require(
            bool(kernel["current"]) and kernel["current"] in kernel["available"], "power kernel"
        )


def scores(raw):
    d = csv.DictReader(io.StringIO(raw.decode("ascii")))
    require(
        d.fieldnames
        == ["parent", "visits", "passes", "first", "last", "peak_w1", "peak_w2", "score", "date"],
        "file header",
    )
    keys = []
    values = []
    for row in d:
        require(len(row) == 9 and row["passes"] in ("1", "0"), "columns")
        val = row.pop("score")
        require(bool(val) == bool(row["date"]), "peak score")
        if val:
            x = float(val)
            require(math.isfinite(x) and x > 0 and repr(x) == val, "score encoding")
            values.append(x)
        keys.append(row)
    ids = [int(row["parent"]) for row in keys]
    require(len(ids) == 823 and ids == sorted(set(ids)), "ordered sources")
    return keys, np.array(values)


def compare_files(first, other, expected):
    old, a = scores(first)
    new, b = scores(other)
    require(
        old == new and len(a) == len(b) == expected["shared_candidates"] == 238,
        "same candidate fields",
    )
    changes = photometry.counts(a, b)
    require(
        changes["changed"] == expected["score_changes"]
        and changes["max_relative"] == expected["max_relative"],
        "score comparison",
    )
    return changes


def verify_document(doc, job, version, wheel, meta, earlier, folder):
    identity = doc["identity"]
    identify(identity, wheel, meta, version)
    measured, tables, restricted = sensitivity.load()
    reference = measured["inputs"]
    inp = doc["inputs"]
    require(inp == dict(reference, visits=inp["visits"]), "identical exposures and selection")
    table = doc["table"]
    require(
        table["selection"] == inp["selection"] and table["keys"] == tables["default"]["keys"],
        "same magnitudes",
    )
    require(table["visits"] == inp["visits"], "native visit bytes")
    observed = doc["observations"]
    comparisons = doc["comparisons"]
    require(set(observed) == set(comparisons) == set(study.MODES), "three comparisons")
    files = {}
    for mode in study.MODES:
        item = observed[mode]
        r = item["result"]
        require(
            r["fits"] == item["native_fits"] == 1610
            and r["edges"] == measured["observed"]["edges"],
            "all fits and boundaries",
        )
        require(
            item["decisions"] == CHECK
            and comparisons[mode]["masks_and_dates"] == [CHECK, CHECK]
            and not comparisons[mode]["changed"]
            and comparisons[mode]["n"] == 823,
            "decision agreement",
        )
        if mode == "native":
            require(r["samples"] == table["visits"], "visit input")
            if version.endswith("-limited"):
                require(r == restricted["observed"], "restricted conversion on x86")
            else:
                require(
                    r == earlier["infrared"]["result"], "same result as the installed public wheel"
                )
        else:
            target = measured if mode == "default" else restricted
            require(r == target["observed"], "common conversion produced the corresponding result")
        checksum = job["files"][f"{version}/{mode}.csv"]
        raw = (folder / (checksum + ".csv")).read_bytes()
        require(r["file"] == checksum == digest(raw), "candidate file")
        files[mode] = raw
    counts = {}
    for mode in study.MODES:
        counts[mode] = compare_files(files["default"], files[mode], comparisons[mode])
    return counts


def read():
    require(sha(HERE / "METHOD.md") == study.PLAN, "method")
    entries = reconstruct.index()
    require(set(entries) == {"flux-" + h for h in LAYOUT}, "all platforms")
    for key in ("archive", "job", "artifact"):
        require(len({job[key] for job in entries.values()}) == len(entries), "different " + key)
    installed = downloads.read()[1]
    wheels = catalog.read(7)
    seen = set()
    documents = {}
    for host, versions in LAYOUT.items():
        job = entries["flux-" + host]
        validate_job(job, host)
        for file, checksum in job["files"].items():
            if file.endswith(".csv"):
                seen.add(checksum + ".csv")
        for version in versions:
            py = version.split("-")[0]
            stem = catalog.key(host, py)
            label = catalog.HOSTS[host][0] + version.replace(".", "")
            path = ARCHIVE / (label + ".json")
            raw = path.read_bytes()
            doc = json.loads(raw)
            require(
                digest(raw) == job["files"][version + "/comparison.json"]
                and raw == canonical(doc) + b"\n",
                "record hash",
            )
            seen.add(path.name)
            earlier = installed[7, catalog.HOSTS[host][0], py]
            counts = verify_document(doc, job, version, *wheels[stem], earlier, ARCHIVE)
            documents[label] = dict(report=doc, counts=counts, job=job["job"])
    require({x.name for x in ARCHIVE.iterdir()} == seen | {"index.json"}, "file inventory")
    return documents
