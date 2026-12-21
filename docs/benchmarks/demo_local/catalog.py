"""Rebuild and verify the hosted comparison on every supported preview wheel."""

import json
import re
import zipfile
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import catalog as base
from docs.benchmarks.doctor_check.prepare import validate_wheel, write
from docs.benchmarks.eclipse_grid.study import canonical, digest

HERE = Path(__file__).resolve().parent
INSTALLED = {7: 179, 8: 22}


class Run(NamedTuple):
    version: int
    revision: str
    ids: dict
    passed: dict
    checksum: str

    @property
    def folder(self):
        return HERE / f"v{self.version}"


ORIGINAL = Run(
    1,
    "6a207f79b7d69c9dd185b0fc35d82f7cb22cb8d5",
    {7: 50804782082, 8: 50804803513},
    {7: dict(x86=2386, arm=1617, apple=1617), 8: dict(x86=2329, arm=1636, apple=1636)},
    "4bbcfff4ae415113247b34ea9d7295b60fa8f0f8fe4261ac23fe269c04a11789",
)

BALANCED = Run(
    2,
    "730d964e29db5f0040efd771f47c5f72b6d80781",
    {7: 50816242641, 8: 50816271977},
    {7: dict(x86=2397, arm=1628, apple=1628), 8: dict(x86=2340, arm=1647, apple=1647)},
    "dcfac126950bb31dfbbeb05b968210416b33dc29c1e2c7957d674a29e7804932",
)


def stem(edition, host, py):
    return f"v{edition}-{base.key(host, py)}"


def verify(run, row, files):
    ed, py, host = row["edition"], row["python"], row["host"]
    keys = {"routes", "demo"} | ({"science"} if ed == 8 else set())
    require(
        keys == set(files) and all(digest(v) == row[k] for k, v in files.items()), "record digest"
    )
    require(row["revision"] == run.revision and row["run"] == run.ids[ed], "build and run")
    doc = json.loads(files["routes"])
    base.inspect(ed, host, py, doc)
    label, os, cpu, *_ = base.HOSTS[host]
    active = doc["enabled"]
    require(row["installed"] == INSTALLED[ed] and row["passed"] == run.passed[ed][label], "tests")
    require(row["name"] == doc["filename"] and row["sha"] == doc["wheel_sha256"], "wheel identity")
    require(active["native_sha256"] == row["native"], "extension identity")
    require(re.fullmatch("[0-9a-f]{64}", row["archive"]), "hosted digest")
    require(all(type(row[k]) is int and row[k] > 0 for k in ("id", "aid")), "job and archive")
    if ed == 8:
        extra = json.loads(files["science"])
        require(
            extra["engine"] == row["native"]
            and extra["wheel_sha256"] == row["sha"]
            and extra["wheel"] == row["name"]
            and extra["build"] == doc["build"]
            and extra["binary"] == doc["reference_sha256"],
            "scientific comparison",
        )
        base.probe.verify(extra)
    data = json.loads(files["demo"])
    require(canonical(data) + b"\n" == files["demo"], "demo encoding")
    versions = active["versions"]
    expected = dict(
        os=os,
        architecture=cpu,
        native=row["native"],
        **{k: versions[k] for k in ("python", "numpy", "astropy", "rastropy")},
    )
    require(data["machine"] == expected and data["format"] == run.version, "demo installation")
    return data


def archive(run, folder, source, edition, host, py):
    """Read foreign wheels as ZIP data and verify each source payload against the sdist."""
    key = stem(edition, host, py)
    row = json.loads((folder / (key + ".json")).read_bytes())
    require((row["host"], row["python"]) == (host, py), "job matrix")
    path = folder / "archives" / (key + ".zip")
    require(sha(path) == row["archive"], "hosted archive")
    blobs = dict(routes="routes.json", demo="demo.json")
    if edition == 8:
        blobs["science"] = "probe.json"
    with zipfile.ZipFile(path) as z:
        require(sorted(z.namelist()) == sorted([*blobs.values(), row["name"]]), "zip contents")
        raw = z.read(row["name"])
        files = {k: z.read(name) for k, name in blobs.items()}
    doc = json.loads(files["routes"])
    row["edition"] = edition
    row["native"] = doc["enabled"]["native_sha256"]
    row["installed"] = validate_wheel(raw, source, edition, host, py, doc)
    if "science" in files:
        row["science"] = digest(files["science"])
    verify(run, row, files)
    return row, raw, files


def prepare(run, folder, roots, *, check=False):
    """Capture verified digests and metadata. Keep binaries outside Git."""
    entries = []
    for ed in (7, 8):
        for py in base.PYTHONS:
            for host in base.HOSTS:
                row, _, files = archive(run, folder, roots[ed], ed, host, py)
                entries.append(row)
                key = stem(ed, host, py)
                for tag, payload in files.items():
                    write(run.folder / key / (tag + ".json"), payload, check)
    raw = (json.dumps(entries, sort_keys=True, indent=2) + "\n").encode()
    if run.checksum or check:
        require(digest(raw) == run.checksum, "registry checksum")
    write(run.folder / "records.json", raw, check)
    return digest(raw)


def read(run):
    file = run.folder / "records.json"
    require(sha(file) == run.checksum, "job registry")
    entries = json.loads(file.read_bytes())
    require(
        [(x["edition"], x["python"], x["host"]) for x in entries]
        == [(ed, py, host) for ed in (7, 8) for py in base.PYTHONS for host in base.HOSTS],
        "both editions, all platforms",
    )
    for attr in ("name", "archive", "native", "id", "aid", "demo", "routes", "sha"):
        require(len({r[attr] for r in entries}) == 18, "unique " + attr)
    result = {}
    for e in entries:
        key = stem(e["edition"], e["host"], e["python"])
        files = {p.stem: p.read_bytes() for p in (run.folder / key).glob("*.json")}
        result[key] = e, verify(run, e, files)
    return result
