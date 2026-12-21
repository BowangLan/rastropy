"""Replay only the recorded exposure-to-flux inputs with unmodified Astropy."""

import argparse
import json
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check, convert, photometry, replay, sensitivity
from examples import infrared_search as app

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "records"
INDEX = "badf5640c42d3019aea79c6ceb087b3d615836e6967714a394a852d154058bc5"


def index():
    raw = (ARCHIVE / "index.json").read_bytes()
    require(digest(raw) == INDEX, "archive index")
    return json.loads(raw)


def native(arch, version, job):
    raw = (ARCHIVE / (arch + version.replace(".", "") + ".json")).read_bytes()
    require(digest(raw) == job["files"][version + "/comparison.json"], "comparison")
    return json.loads(raw)


def programs():
    labels = {"ubuntu-24.04": "x86", "ubuntu-24.04-arm": "arm", "macos-15": "apple"}
    jobs = index()
    inventory = {}
    for label, arch in labels.items():
        job = jobs["flux-" + label]
        versions = sorted({q.split("/")[0] for q in job["files"]})
        for version in versions:
            doc = native(arch, version, job)
            require(doc["identity"]["host"] == label, "host")
            key = doc["table"]["expanded"]
            item = inventory.setdefault(key, dict(report=doc, hosts=[]))
            exemplar = item["report"]
            for field in ("inputs", "table"):
                require(exemplar[field] == doc[field], "same conversion")
            require(
                exemplar["observations"]["native"] == doc["observations"]["native"], "same output"
            )
            item["hosts"].append(arch + "-" + version)
    return inventory


def solve(folder, visits, membership, rows, mag, doc, serial):
    table = doc["table"]
    require(table["unique"] and digest(mag.tobytes()) == table["order"], "magnitude array")
    flux = photometry.expand(table, mag)
    v = photometry.reconstruct(visits, membership, rows, table)
    require(
        check.input_record(folder / "input.fits", visits.parents, rows, v, membership)
        == doc["inputs"],
        "visit arrays",
    )
    csv = folder / f"fit-{serial}.csv"
    answer, choices, edges, states = replay.solve(v, csv)
    output = doc["observations"]["native"]
    require(answer == output["result"], "reconstructed full result")
    require(csv.read_bytes() == (ARCHIVE / (answer["file"] + ".csv")).read_bytes(), "recorded CSV")
    require(
        digest(canonical(sensitivity.normalized(choices, states))) == output["decisions"],
        "decisions",
    )
    scores = np.array([s.peak.score for s in choices if s.peak is not None], dtype="<f8")
    return (
        dict(exposure_flux=flux, visit_flux=v.flux, visit_error=v.errors, score=scores),
        (choices, states),
        edges,
    )


def rebuild(folder, inventory):
    require("rastropy" not in sys.modules, "fresh stock interpreter")
    path = folder / "input.fits"
    convert.build(path, *convert.source(photometry.HERE))
    parents, rows = app.read(path)
    v, m = app.prepare(parents, rows)
    mag = photometry.magnitudes(rows, m.clean)
    _, tables, _ = sensitivity.load()
    reference = tables["default"]["expanded"]
    base, initial, edges = solve(folder, v, m, rows, mag, inventory[reference]["report"], 0)
    info = {}
    for i, (key, spec) in enumerate(inventory.items(), 1):
        doc = spec["report"]
        if key == reference:
            values, other, fit = base, initial, edges
        else:
            values, other, fit = solve(folder, v, m, rows, mag, doc, i)
        require(len(fit) == len(edges) == 823, "all hosts")
        for left, right in zip(fit, edges, strict=True):
            if left is None or right is None:
                require(left is right, "same omitted curves")
            else:
                require(len(left) == len(right) == 2, "both bands")
                require(
                    all(a.tobytes() == b.tobytes() for a, b in zip(left, right, strict=True)),
                    "boundary bytes",
                )
        result = doc["observations"]["native"]["result"]
        report = sensitivity.compare_draw(initial, other)
        require(report == doc["comparisons"]["native"], "decision changes")
        effects = {k: photometry.counts(base[k], a) for k, a in values.items()}
        if key == tables["restricted"]["expanded"]:
            require(all(effects[k] == z for k, z in tables["effects"].items()), "previous study")
        info[key] = dict(
            hosts=spec["hosts"], csv=result["file"], observed=effects, decisions=report
        )
    require("rastropy" not in sys.modules, "original Astropy")
    return canonical(info) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data.conf.allow_internet = False
    with warnings.catch_warnings(), TemporaryDirectory() as tmp:
        warnings.simplefilter("error")
        raw = rebuild(Path(tmp), programs())
    target = HERE / "differences.json"
    if args.check:
        require(target.read_bytes() == raw, "archived comparisons")
    else:
        with target.open("xb") as f:
            f.write(raw)
    print("Verified", len(json.loads(raw)), "distinct conversions against stock Astropy")
