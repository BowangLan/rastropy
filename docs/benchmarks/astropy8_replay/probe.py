"""Run the same-host time-series agreement checks inside a clean preview installation."""

import argparse
import json
import platform
import sys
import tempfile
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.arm_timeseries import probe
from docs.benchmarks.astropy8_replay import audit
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_survey import check, replay
from examples import infrared_search as ir
from rastropy import _native, _profile
from rastropy.stats import bayesian_blocks as direct

EDITION = "0.13.0+astropy8"
ARCH = {
    ("Linux", "x86_64"): "manylinux2014_x86_64",
    ("Linux", "aarch64"): "manylinux2014_aarch64",
    ("Darwin", "arm64"): "macosx_11_0_arm64",
}


def infrared(folder):
    """Repeat a two-band survey with the stock implementation, a direct import and a scope."""
    visits, original = replay.observations(folder)
    require(len(visits.parents) == 823 and original["fits"] == 1610, "two-band sample")
    signature = check.arrays(*visits)
    before = probe.bindings()
    stock = replay.solve(visits, folder / "stock.csv")[0]
    require(check.arrays(*visits) == signature and before == probe.bindings(), "reference state")
    with rt.capture_dispatch(details=True) as trace:
        fitted = ir.fit(visits, direct)
        choices, states = ir.detect(visits, fitted)
        path = folder / "direct.csv"
        ir.save(path, choices)
        answer = check.partitions(visits, fitted, states, choices)
        answer["file"] = check.check_file(path, choices)
    require(check.arrays(*visits) == signature and before == probe.bindings(), "direct state")
    with rt.capture_dispatch(details=True) as wrapped, rt.accelerate_bayesian_blocks():
        scoped = replay.solve(visits, folder / "scope.csv")[0]
    require(check.arrays(*visits) == signature and before == probe.bindings(), "scoped state")
    require(answer == stock == scoped, "survey boundaries, masks and predictions")
    records = {("stats.bayesian_blocks", "rust", "measures"): original["fits"]}
    require(trace == wrapped == records, "infrared execution routes")
    raw = (folder / "stock.csv").read_bytes()
    for name in ("direct", "scope"):
        require((folder / (name + ".csv")).read_bytes() == raw, "complete prediction files")
    return dict(
        sources=len(original["parents"]),
        sample=original["sizes"],
        exposures=original["exposures"],
        selection=original["selection"],
        result=stock,
        native_per_route=sum(trace.values()),
    )


def verify(doc):
    """Check counts and per-curve/period results. Do not substitute identities between platforms."""
    target = ARCH[doc["system"], doc["machine"]]
    index = json.loads(audit.INDEX.read_bytes())
    audit.check(index)
    require(doc["binary"] == index["8.0.3"][target]["binary"], "installed BLS reference")
    ver = doc["versions"]
    minor = ".".join(ver["python"].split(".")[:2])
    require(minor in {"3.11", "3.12", "3.13"} and ver["rastropy"] == EDITION, "preview")
    numpy = "2.4.6" if minor == "3.11" else "2.5.5"
    require(ver["numpy"] == numpy and ver["astropy"] == "8.0.3", "reference versions")
    require(doc["warnings"] == [] and not any(doc["runtime"].values()), "conditions")
    require(len(doc["curves"]) == 27 and len(doc["grids"]) == 48, "complete probe")
    for row in doc["curves"]:
        native = row["mode"] != "events" or row["n"] >= 32
        expected = "rust" if native else "astropy"
        require(row["matched"] and row["stock"] == row["direct"] == row["scope"], "edge bytes")
        events = row["direct_route"]
        require(len(events) == 1 and events == row["scope_route"], "trace")
        name, route, _, count = events[0]
        require((name, route, count) == ("stats.bayesian_blocks", expected, 1), "block route")
    for i, row in enumerate(doc["grids"]):
        native = i not in (0, 24)
        require(row["case"] == i and row["trials"] == 67, "periods")
        require((row["missing"] == 0) == native, "missing fits")
        require(row["matched"] and not row["different"], "defined fields")
        require(row["same_index"] and row["same_mask"], "peak and mask")
        require((row["accepted"], row["declined"]) == (int(native), int(not native)), "scope")
        ((name, route, _, count),) = row["route"]
        require(name == "BoxLeastSquares.power" and count == 1, "call")
        require(route == ("rust" if native else "astropy"), "grid route")
    survey = doc["infrared"]
    require(survey["sources"] == 823 and survey["sample"][0] == 317755, "infrared inputs")
    require(survey["native_per_route"] == survey["result"]["fits"] == 1610, "survey fits")
    require(survey["result"]["counts"][0] == 13349, "survey edges")


def collect(wheel):
    data.conf.allow_internet = False
    package = Path(sys.prefix).resolve()
    native = Path(_native.__file__).resolve()
    for path in (native, Path(rt.__file__), Path(astropy.__file__), Path(np.__file__)):
        require(path.resolve().is_relative_to(package), "installed environments")
    env = _profile._environment()
    bindings = probe.bindings()
    with tempfile.TemporaryDirectory() as tmp, warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        curves = probe.blocks()
        require(probe.bindings() == bindings, "Blocks state")
        grids = probe.searches()
        require(probe.bindings() == bindings, "BLS state")
        survey = infrared(Path(tmp))
        require(probe.bindings() == bindings, "survey state")
    record = dict(
        system=platform.system(),
        machine=platform.machine(),
        versions=env["versions"],
        runtime=env["issues"],
        binary=sha(Path(_impl.__file__)),
        wheel=wheel.name,
        wheel_sha256=sha(wheel),
        engine=sha(native),
        build=_native.build_info(),
        warnings=[[m.category.__name__, str(m.message)] for m in notes],
        curves=curves,
        grids=grids,
        infrared=survey,
    )
    verify(record)
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wheel", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    doc = collect(args.wheel)
    with args.output.open("x") as f:
        json.dump(doc, f, sort_keys=True, allow_nan=False, separators=(",", ":"))
        f.write("\n")
    print("27 curves, 48 grids and 1,610 infrared fits checked", doc["versions"])
