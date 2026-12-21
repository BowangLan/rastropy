"""Reconcile the published wheel, installed files, CLI probes and two real-data searches."""

import argparse
import importlib.metadata
import json
import platform
import sys
import tempfile
import warnings
from pathlib import Path
from urllib.parse import unquote, urldefrag
from urllib.request import urlopen
from zipfile import ZipFile

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.doctor_check import eclipses
from docs.benchmarks.eclipse_grid.study import canonical
from rastropy import _native
from scripts.check_preview_routes import doctor

ZTF = "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff"
EDGES = "ddbee7c5dcfba5afb3429c26773c1a5afd1a36b8786f8ac505c38e971b17b568"


def installation(folder, edition, row):
    """Compare every archived file except RECORD, which the installer rewrites."""
    dist = importlib.metadata.distribution("rastropy")
    require(dist.version == c.VERSIONS[edition], "installed version")
    prefix = Path(sys.prefix).resolve()
    for m in (rt, _native, astropy, _impl, np):
        require(Path(m.__file__).resolve().is_relative_to(prefix), "installed modules")
    url, fragment = urldefrag(row["url"])
    require(fragment == "sha256=" + row["sha"], "wheel URL hash")
    origin = json.loads(dist.read_text("direct_url.json"))
    require(unquote(origin["url"]) == unquote(url), "installation origin")
    target = folder / row["name"]
    with urlopen(url, timeout=120) as src, target.open("xb") as out:
        out.write(src.read())
    require(sha(target) == row["sha"], "public download digest")
    with ZipFile(target) as wheel:
        names = wheel.namelist()
        files = [n for n in names if not n.endswith(".dist-info/RECORD")]
        require(len(set(names)) == len(names) == len(files) + 1, "wheel inventory")
        require(len(files) == row["installed"], "installed file count")
        for name in files:
            path = Path(dist.locate_file(name)).resolve()
            require(path.is_relative_to(prefix) and path.read_bytes() == wheel.read(name), name)
    return dict(origin=origin["url"], downloaded=sha(target), installed=len(files))


def check_install(doc, edition, row, record):
    require(doc["tag"] == c.TAGS[edition] and doc["host"] == row["host"], "identity")
    require(doc["python"] == row["python"], "Python")
    check = doc["installation"]
    require(unquote(check["origin"]) == unquote(urldefrag(row["url"]).url), "public URL")
    require(check["downloaded"] == row["sha"] and check["installed"] == row["installed"], "files")
    require(doc["reference"] == record["reference_sha256"], "reference library")
    require(doc["native"] == row["native"] == doc["enabled"]["native_sha256"], "native library")
    for name, disabled in (("enabled", False), ("disabled", True)):
        info = doc[name]
        c.routes(info, disabled)
        require(info["versions"]["python"].startswith(row["python"] + "."), "Python ABI")
        expected = json.loads(json.dumps(record[name]))
        # The consumer may use another CPython patch version on the same ABI.
        expected["versions"]["python"] = info["versions"]["python"]
        require(info == expected, "installed doctor report")
    require(doc["runtime"] == {k: v for k, v in doc["enabled"].items() if k != "probes"}, "profile")
    require(doc["boundaries"] == ZTF, "ZTF boundaries")
    calls = doc["dispatch"]
    require(
        len(calls) == 2 and all(r["operation"] == "stats.bayesian_blocks" for r in calls), "ZTF"
    )
    require({r["backend"]: r["calls"] for r in calls} == {"rust": 82, "astropy": 2}, "routing")
    ir = doc["infrared"]
    require(ir["sources"] == 823 and ir["sample"][0] == 317755, "WISE exposures")
    require(ir["native_per_route"] == ir["result"]["fits"] == 1610, "two native routes")
    require(ir["result"]["counts"] == [13349, 1538] and ir["result"]["edges"] == EDGES, "edges")
    require(doc["warnings"] == [], "no unexpected warnings")
    if row["python"] == "3.12":
        eclipses.compare(doc["stock"], doc["rust"], doc["reference"], doc["native"])
    else:
        require("stock" not in doc and "rust" not in doc, "full grids only on 3.12")


def collect(folder, edition):
    minor = ".".join(platform.python_version().split(".")[:2])
    (host,) = [
        k for k, fields in c.HOSTS.items() if fields[1:3] == (platform.system(), platform.machine())
    ]
    row, build = c.read(edition)[c.key(host, minor)]
    package = installation(folder, edition, row)
    data.conf.allow_internet = False
    profile = json.loads((folder / "profile.json").read_bytes())
    output = sha(folder / "fast.csv")
    require(output == sha(folder / "original.csv"), "identical ZTF CSV")
    with warnings.catch_warnings(record=True) as notes, tempfile.TemporaryDirectory() as tmp:
        warnings.simplefilter("always")
        survey = c.probe.infrared(Path(tmp))
    answer = dict(
        tag=c.TAGS[edition],
        host=host,
        python=minor,
        installation=package,
        reference=sha(Path(_impl.__file__)),
        native=sha(Path(_native.__file__)),
        runtime=profile["runtime"],
        dispatch=profile["dispatch"],
        boundaries=output,
        enabled=doctor(False),
        disabled=doctor(True),
        infrared=survey,
        warnings=[[m.category.__name__, str(m.message)] for m in notes],
    )
    if minor == "3.12":
        for arm in ("stock", "rust"):
            answer[arm] = json.loads((folder / (arm + ".json")).read_bytes())
    check_install(answer, edition, row, build)
    return answer


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("edition", type=int, choices=(7, 8))
    cli.add_argument("directory", type=Path)
    cli.add_argument("output", type=Path)
    opts = cli.parse_args()
    result = collect(opts.directory, opts.edition)
    with opts.output.open("xb") as stream:
        stream.write(canonical(result) + b"\n")
    print("INSTALLED_CHECK", opts.output.name, sha(opts.output))
