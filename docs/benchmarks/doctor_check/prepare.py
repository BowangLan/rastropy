"""Check the 18 release archives offline and rebuild the two sets of download files."""

import argparse
import base64
import csv
import hashlib
import io
import json
import zipfile
from email.parser import BytesParser
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.doctor_check import catalog as c


def validate_wheel(raw, source, edition, host, py, record):
    """Inspect a wheel for another platform as data. Compare every packaged source file."""
    c.inspect(edition, host, py, record)
    require(c.digest(raw) == record["wheel_sha256"], "wheel digest")
    version = c.VERSIONS[edition]
    info = f"rastropy-{version}.dist-info/"
    package = source / "src"
    files = {p.relative_to(package).as_posix(): p for p in (package / "rastropy").rglob("*.py")}
    require("rastropy/_probe.py" in files, "probe included")
    notice = "rastropy/THIRD_PARTY_NOTICES.txt"
    files[notice] = package / notice
    files[info + "licenses/LICENSE"] = source / "LICENSE"
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        (native,) = [n for n in names if n.startswith("rastropy/_native.") and n.endswith(".so")]
        require(
            c.digest(archive.read(native)) == record["enabled"]["native_sha256"],
            "doctor binary digest",
        )
        index = info + "RECORD"
        expected = (
            set(files)
            | {index, native}
            | {
                info + s
                for s in (
                    "WHEEL",
                    "METADATA",
                    "entry_points.txt",
                    "sboms/rastropy-native.cyclonedx.json",
                )
            }
        )
        require(len(names) == len(expected) and set(names) == expected, "package contents")
        rows = list(csv.reader(io.StringIO(archive.read(index).decode())))
        require(len(rows) == len(names) and {r[0] for r in rows} == expected, "file inventory")
        for name, checksum, size in rows:
            if name == index:
                require(checksum == size == "", "RECORD entry")
                continue
            body = archive.read(name)
            sha256 = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b"=").decode()
            require(checksum == "sha256=" + sha256 and size == str(len(body)), name + " digest")
            if name in files:
                require(files[name].read_bytes() == body, name + " source")
        meta = BytesParser().parsebytes(archive.read(info + "METADATA"))
        require(meta["Name"] == "rastropy" and meta["Version"] == version, "project metadata")
        require("timeseries" in meta.get_all("Provides-Extra", []), "extra")
        readme = (source / "README.md").read_bytes()
        require(meta.get_payload(decode=True) in (readme, readme + b"\n"), "README")
        abi = "cp" + py.replace(".", "")
        wheel = BytesParser().parsebytes(archive.read(info + "WHEEL"))
        require(wheel.get_all("Tag") == [f"{abi}-{abi}-{c.HOSTS[host][3]}"], "platform")
        require(wheel["Root-Is-Purelib"] == "false", "non-pure wheel")
    return len(expected) - 1


def archive(data, source, edition, host, py):
    stem = c.key(host, py)
    key = f"v{edition}-{stem}"
    row = json.loads((data / (key + ".json")).read_bytes())
    require(row["revision"] == c.REVISION and row["run"] == c.RUNS[edition], "source and run")
    require((row["python"], row["host"]) == (py, host), "job")
    path = data / "archives" / (key + ".zip")
    require(sha(path) == row["archive"], "hosted archive checksum")
    wheel_name = c.name(edition, host, py)
    require(row["name"] == wheel_name, "hosted filename")
    with zipfile.ZipFile(path) as z:
        names = [wheel_name, "routes.json"]
        if edition == 8:
            names.append("probe.json")
        require(sorted(z.namelist()) == sorted(names), "artifact inventory")
        raw = z.read(wheel_name)
        probes = z.read("routes.json")
        science = z.read("probe.json") if edition == 8 else None
    row["native"] = json.loads(probes)["enabled"]["native_sha256"]
    row["url"] = c.address(edition, wheel_name, row["sha"])
    records = {f"{stem}.json": probes}
    if science is not None:
        row["science"] = c.digest(science)
        records[f"{stem}-science.json"] = science
    row["installed"] = validate_wheel(raw, source, edition, host, py, json.loads(probes))
    c.validate(edition, row, probes, science)
    return row, raw, records


def write(path, value, check=False):
    if check or path.is_file():
        require(path.read_bytes() == value, "rebuild " + path.name)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(value)


def prepare(data, source, edition, *, check=False):
    rows, binaries, evidence = [], {}, {}
    for py in c.PYTHONS:
        for host in c.HOSTS:
            row, raw, records = archive(data, source, edition, host, py)
            binaries[row["name"]] = raw
            rows.append(row)
            evidence.update(records)
            print(row["name"], row["installed"], "installed", row["passed"], "tests")
    files = c.assets(edition, rows)
    for leaf, value in files.items():
        write(ROOT / "docs/releases" / c.TAGS[edition] / leaf, value, check)
    for leaf, value in evidence.items():
        write(c.HERE / str(edition) / leaf, value, check)
    if not check:
        for leaf, value in {**files, **binaries}.items():
            write(data / c.TAGS[edition] / leaf, value)
    return c.read(edition)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("edition", type=int, choices=(7, 8))
    parser.add_argument("--check", action="store_true")
    prepare(**vars(parser.parse_args()))
