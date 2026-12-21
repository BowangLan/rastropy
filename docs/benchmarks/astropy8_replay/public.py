"""Verify the binary selected by uv and repeat the numerical checks on a public download."""

import argparse
import importlib.metadata as metadata
import json
import platform
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urldefrag
from urllib.request import urlopen
from zipfile import ZipFile

from docs.benchmarks.astropy8_replay import catalog, probe
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_survey import replay


def expected():
    key = (sys.platform, platform.machine(), f"3.{sys.version_info.minor}")
    (entry,) = [w for w in catalog.catalog() if (w["system"], w["machine"], w["python"]) == key]
    return entry


def installation(folder, entry):
    dist = metadata.distribution("rastropy")
    url, check = urldefrag(entry["url"])
    link = json.loads(dist.read_text("direct_url.json"))["url"]
    require(unquote(link) == unquote(url) and check == "sha256=" + entry["sha"], "origin")
    require(dist.version == probe.EDITION, "selected version")
    path = folder / entry["name"]
    with urlopen(url, timeout=90) as incoming, path.open("xb") as dest:
        dest.write(incoming.read())
    require(sha(path) == entry["sha"], "public wheel checksum")
    with ZipFile(path) as wheel:
        names = wheel.namelist()
        require(len(set(names)) == len(names) == 19, "release archive")
        emitted = [n for n in names if not n.endswith(".dist-info/RECORD")]
        require(len(emitted) == 18, "installed inventory")
        for name in emitted:
            installed = Path(dist.locate_file(name)).resolve()
            require(installed.is_relative_to(Path(sys.prefix).resolve()), "outside installation")
            require(installed.read_bytes() == wheel.read(name), "installed " + name)
    return path, len(emitted)


def compare(entry, doc):
    path = catalog.HERE / catalog.filename(entry)
    require(sha(path) == entry["probe"], "build job fingerprint")
    build = json.loads(path.read_bytes())
    catalog.check(entry, build)
    require(doc["installed"] == 18 and doc["source"] == entry["url"], "public installation")
    require(
        doc["ztf"] == "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff",
        "ZTF boundaries",
    )
    public = doc["probe"]
    catalog.check(entry, public)
    for key in ("binary", "engine", "wheel_sha256"):
        require(public[key] == build[key], "release identity " + key)
    # The same x86 wheel detects AVX and AVX-512 at run time. Keep the
    # reported width on each host, checking all compile-time fields.
    built = dict(build["build"])
    loaded = dict(public["build"])
    for env in (built, loaded):
        lanes = env.pop("jackknife_variance_lanes")
        allowed = (1, 4, 8) if public["machine"] == "x86_64" else (1,)
        require(type(lanes) is int and lanes in allowed, "runtime lane count")
    require(loaded == built, "compile-time flags")
    require(doc["predictions"] == public["infrared"]["result"]["file"], "survey predictions")


def collect(folder):
    entry = expected()
    wheel, count = installation(folder, entry)
    numerics = probe.collect(wheel)
    csv = folder / "predictions.csv"
    with tempfile.TemporaryDirectory() as temp:
        visits, _ = replay.observations(Path(temp))
        result, *_ = replay.solve(visits, csv)
    require(result == numerics["infrared"]["result"], "repeated stock prediction")
    ztf = sha(folder / "original.csv")
    require(ztf == sha(folder / "fast.csv"), "profiled ZTF output")
    doc = dict(
        source=entry["url"],
        installed=count,
        ztf=ztf,
        predictions=sha(csv),
        probe=numerics,
        os=platform.platform(),
        packages={s: metadata.version(s) for s in ("pyerfa", "scipy", "astropy-iers-data")},
    )
    compare(entry, doc)
    with (folder / "public.json").open("x") as stream:
        json.dump(doc, stream, sort_keys=True, allow_nan=False, separators=(",", ":"))
        stream.write("\n")
    print(entry["name"], entry["sha"], "verified", doc["predictions"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    collect(parser.parse_args().folder.resolve())
