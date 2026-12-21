"""Check the public installation and compare the observed J1637 grid on the same host."""

import argparse
import importlib.metadata
import json
import os
import platform
import re
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urldefrag
from urllib.request import urlopen
from zipfile import ZipFile

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid import worker
from docs.benchmarks.eclipse_grid.study import canonical, digest, verify_outcome
from docs.benchmarks.keller_sample.worker import bindings
from examples.keller_population import peak

HERE = Path(__file__).resolve().parent
TAG = "preview-20261221-b6811fd"
INDEX = ROOT / "docs/releases" / TAG
BASE = f"https://github.com/BowangLan/rastropy/releases/download/{TAG}"
INITIAL = "01de1a39392f1b2e00fcd3d040963b8cdabe4bf657d905e7966f4566a783129a"
TARGETS = {
    ("linux", "x86_64"): "x86_64-unknown-linux-gnu",
    ("linux", "aarch64"): "aarch64-unknown-linux-gnu",
    ("darwin", "arm64"): "aarch64-apple-darwin",
}


def expected():
    items = json.loads((INDEX / "builds.json").read_bytes())
    key = platform.machine(), sys.platform, f"{sys.version_info.major}.{sys.version_info.minor}"
    (build,) = [b for b in items["wheels"] if (b["machine"], b["system"], b["python"]) == key]
    url = f"{BASE}/{build['name']}"
    require(urldefrag(build["url"]) == (url, "sha256=" + build["sha"]), "release URL")
    return build, url


def installation(folder):
    import rastropy
    from rastropy import _native

    meta, url = expected()
    dist = importlib.metadata.distribution("rastropy")
    require(json.loads(dist.read_text("direct_url.json"))["url"] == url, "unexpected source")
    path = folder / meta["name"]
    if not path.is_file():
        with urlopen(url, timeout=60) as res, path.open("xb") as f:
            f.write(res.read())
    require(sha(path) == meta["sha"], "wheel digest")
    installed = 0
    with ZipFile(path) as wheel:
        for name in wheel.namelist():
            if name.endswith(".dist-info/RECORD"):
                continue  # the installer regenerates this file
            target = Path(dist.locate_file(name)).resolve()
            require(target.is_relative_to(Path(sys.prefix).resolve()), "outside environment")
            require(wheel.read(name) == target.read_bytes(), f"changed {name}")
            installed += 1
    lib = Path(_native.__file__).resolve()
    require(lib.parent == Path(rastropy.__file__).resolve().parent, "mixed import")
    require(lib.samefile(dist.locate_file("rastropy/" + lib.name)), "library origin")
    require(installed == 175, "unexpected wheel inventory")
    require(astropy.__version__ == "7.2.4", "Astropy pin")
    require(np.__version__ == ("2.4.6" if meta["python"] == "3.11" else "2.5.5"), "NumPy pin")
    require(sha(folder / "fast.csv") == sha(folder / "original.csv"), "boundary CSVs")
    return dict(
        python=platform.python_version(),
        numpy=np.__version__,
        astropy=astropy.__version__,
        bls=sha(Path(_impl.__file__)),
        platform=platform.platform(),
        kernel=[sys.platform, platform.system(), platform.release(), platform.machine()],
        wheel=meta["name"],
        sha256=sha(path),
        installed=installed,
        native=sha(lib),
        build=_native.build_info(),
        boundaries=sha(folder / "fast.csv"),
        calls=json.loads((folder / "profile.json").read_bytes())["dispatch"],
    )


def observed(rust):
    require(__debug__ and "rastropy" not in sys.modules, "clean interpreter")
    data.conf.allow_internet = False
    before = bindings()
    route = native = None
    context = nullcontext()
    if rust:
        import rastropy
        from rastropy import _native

        native = sha(Path(_native.__file__))
        context = rastropy.accelerate_transit_search(workers=1)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        inputs = worker.prepare("j1637")
        model, t, _, periods, widths = inputs[:5]
        start = worker.snapshot(*inputs[:5])
        with context as scope:
            result = peak(model, t, periods, widths)
        outcome = worker.outcome(inputs, result, start)
    if rust:
        route = [scope.accepted, scope.declined, scope.last_workers, scope.restored]
    require(bindings() == before and (rust or "rastropy" not in sys.modules), "state")
    return dict(
        science=outcome,
        bls=sha(Path(_impl.__file__)),
        native=native,
        route=route,
    )


def identity(row, item, initial):
    """Keep the original platform text. CPython may append the Mac binary format."""
    system, machine = item["system"], item["machine"]
    require(row["build"]["target"] == TARGETS[system, machine], "Rust target")
    name = row["platform"]
    if system == "darwin":
        name = name.removesuffix("-Mach-O")
        require(re.fullmatch(r"macOS-[0-9.]+-arm64-arm-64bit", name), "macOS platform")
    else:
        require(name.startswith("Linux-") and f"-{machine}-with-" in name, "Linux platform")
    if initial:
        return name
    kernel, os_name, release, arch = row["kernel"]
    require((kernel, arch) == (system, machine), "wheel platform")
    require(os_name == ("Darwin" if system == "darwin" else "Linux") and release, "kernel")
    if system == "linux":
        require(name.startswith(f"Linux-{release}-{arch}-with-"), "kernel release")
    return name, kernel, os_name, release, arch


def check(answer):
    require(answer["tag"] == TAG, "tag")
    index = json.loads((INDEX / "builds.json").read_bytes())
    rows = answer["installs"]
    require(len(rows) == 3, "installations")
    platforms = set()
    for r, py in zip(rows, ("3.11", "3.12", "3.13"), strict=True):
        (item,) = [x for x in index["wheels"] if x["name"] == r["wheel"]]
        require(r["python"].startswith(py + ".") and py == item["python"], "Python ABI")
        require(item["host"] == answer["host"] and item["sha"] == r["sha256"], "artifact")
        platforms.add(identity(r, item, answer["verifier"] == INITIAL))
        require(r["installed"] == 175 and r["build"]["profile"] == "release", "wheel contents")
        require(not r["build"]["fast_math"] and not r["build"]["debug_assertions"], "build")
        require(r["numpy"] == ("2.4.6" if py == "3.11" else "2.5.5"), "NumPy")
        require(r["astropy"] == "7.2.4", "Astropy")
        require(
            r["boundaries"] == "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff",
            "ZTF boundaries",
        )
        calls = r["calls"]
        require(
            len(calls) == 2
            and all(x["operation"] == "stats.bayesian_blocks" for x in calls)
            and {x["backend"]: x["calls"] for x in calls} == {"rust": 82, "astropy": 2},
            "ZTF dispatch",
        )
    require(len(platforms) == 1, "mixed environments")
    original, scoped = answer["original"], answer["scoped"]
    require(original["bls"] == rows[1]["bls"] == scoped["bls"], "same reference")
    require(original["native"] is None and original["route"] is None, "stock import")
    require(rows[1]["native"] == scoped["native"], "native binary")
    require(scoped["route"] == [1, 0, 1, True], "dispatch")
    require(canonical(original["science"]) == canonical(scoped["science"]), "same-host agreement")
    verify_outcome("j1637", scoped["science"])


def collate(base):
    def read(path):
        return json.loads((base / path).read_bytes())

    return dict(
        host=os.environ["CHECK_HOST"],
        run=os.environ["GITHUB_RUN_ID"],
        attempt=os.environ["GITHUB_RUN_ATTEMPT"],
        revision=os.environ["GITHUB_SHA"],
        tag=TAG,
        installs=[read(f"{py}/inspected.json") for py in ("3.11", "3.12", "3.13")],
        original=read("original.json"),
        scoped=read("scoped.json"),
        verifier=sha(Path(__file__)),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", choices=("inspect", "original", "scoped", "combine"))
    cli.add_argument("output", type=Path)
    opts = cli.parse_args()
    root = opts.output.parent.resolve()
    if opts.task == "inspect":
        record = installation(root)
    elif opts.task == "combine":
        record = collate(root)
    else:
        record = observed(opts.task == "scoped")
    raw = canonical(record) + b"\n"
    with opts.output.open("xb") as dest:
        dest.write(raw)
    print(opts.task, digest(raw), flush=True)
    if opts.task == "combine":
        check(record)
