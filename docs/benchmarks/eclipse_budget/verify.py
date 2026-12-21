"""Verify the eight CSV jobs, then compare every star with its earlier observed search."""

import argparse
import json

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_budget import study
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_selection import verify as earlier
from docs.benchmarks.eclipse_selection.completion import ties

REVISION = "6bf8256b3f271dfd34c6fdd8cc30bb1ccca81f6c"
RUN = 50697080419
JOBS = (
    156437242798,
    156437242813,
    156437242810,
    156437243018,
    156437242759,
    156437242663,
    156437242711,
    156437242760,
)
HASHES = (
    "c5e909087019139349d6c24bf9182a90c11a892201512b7125c110edc7d5c67a",
    "046ba4c944a746ca4b74de4de2cf3c8c4718405146f148ca2fe3c324301b97f4",
    "a90dfd7280bf4ae4422ec427b92741bea8460b39915cff0724bd36430e1d515f",
    "c54ec7059bee0160e7b710986cf7f183f59b66829a2e31b9f141730fd083e582",
    "07bfd2350165cd5cab02159c37ac5970bc9da1b870e1c65ad2634961a5e693b4",
    "acc8cae41c24e5ca8f50cf83da96d3e51b54e2025be99221a9aebfee5a4cbc9a",
    "6f8c8f9382060b2219a5294eb386da983f249dc3a32ee59cf46e18ccee304f84",
    "64ade14adb62fff5d6497e37fff4b480dd0353b10c1b7821f88d033ff19d792b",
)
SOURCES = dict(
    files=347, combined="2bdfe4a424f260a46c3f944e6f86aae15bd7edb0d5e36177cae30f0bbd45622f"
)
BOTH = dict(all=790_775_640, screen=81_684_671)


def identity(doc):
    host = doc["host"]
    require(host["revision"] == REVISION and doc["sources"] == SOURCES, "input revision")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "measurement job")
    require(host["python"] == "3.12.16" and host["model"], "measurement host")
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    require(host["platform"].startswith("Linux-") and "x86_64" in host["platform"], "platform")
    require(digest(canonical(doc["stack"])) == earlier.STACK, "reference stack")
    build = dict(doc["build"])
    require(build.pop("jackknife_variance_lanes") in (4, 8), "CPU flags")
    require(digest(canonical(build)) == earlier.BUILD, "native settings")


def read(i, *, expected=None):
    require(type(i) is int and 0 <= i < study.BATCHES, "batch")
    raw = (study.HERE / f"budget{i:02d}.json").read_bytes()
    require(digest(raw) == (HASHES[i] if expected is None else expected), "job digest")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "encoding")
    identity(doc)
    study.verify(doc, i)
    return doc


def compare_band(fitted, series):
    # Both studies normalize only the six indeterminate entries of no-fit trials.
    indices = ties.indices(series)
    missing = np.asarray(series.get("no_fit", []), dtype="<i8")
    fields = series["sha256"]
    checks = dict(
        input=series["input_sha256"],
        state=series["state"],
        arrays={k: fields[k] for k in SCIENCE},
        mask=fields["mask"],
        periods=series["sizes"][1],
        candidate=series["candidate"],
        maxima=len(indices),
        ties=digest(indices.astype("<i8", copy=False)),
        no_fit=len(missing),
        missing=digest(missing),
    )
    require(canonical(checks) == canonical(fitted), "differing fit across studies")


def cross_check(docs, observed):
    """Three comparisons. Same policy and shared targets are checked in study.verify.
    Here we compare the complete CSV job to the independent earlier implementation.
    """
    names = set()
    for doc in docs:
        full = doc["outcomes"]["all"]["bands"]
        for name, pair in full.items():
            require(name in observed and name not in names, "source identity")
            names.add(name)
            counterpart = observed[name]
            require(counterpart["inputs"]["case"] == "observed", "wrong scenario")
            require(set(pair) == set(counterpart["bands"]) == {"short", "long"}, "pair")
            for k in ("short", "long"):
                compare_band(pair[k], counterpart["bands"][k])
    return names


def recorded():
    pairs, _ = earlier.assemble(earlier.registry())
    observed = {
        p.block["science"]["inputs"]["name"]: p.block["science"]
        for p in pairs
        if p.case == "observed"
    }
    require(len(observed) == 64, "earlier sources")
    return observed


def coverage(docs):
    require(len(docs) == study.BATCHES and len(JOBS) == len(set(JOBS)) == study.BATCHES, "jobs")
    require([d["batch"] for d in docs] == list(range(study.BATCHES)), "batch order")
    names = study.signals.sources()
    for d in docs:
        require(d["binaries"] == docs[0]["binaries"], "different builds")
        require(d["stack"] == docs[0]["stack"], "different reference")
        require(
            [r["Source"] for r in d["outcomes"]["all"]["rows"]]
            == [names[i] for i in study.indices(d["batch"])],
            "target order",
        )
    for key, expected in BOTH.items():
        rows = [r for d in docs for r in d["outcomes"][key]["rows"]]
        require(len(rows) == len({r["Source"] for r in rows}) == 64, "source count")
        require(sum(r["epochs"] for r in rows) == 23_462, "exposures")
        require(sum(r["periods"] for r in rows) == expected, "periods")
        selected = {names[i] for i in (study.PASSES if key == "screen" else range(64))}
        require({r["Source"] for r in rows if r["status"] != "skipped"} == selected, "selection")


def all_records(*, git=False):
    require(len(HASHES) == len(set(HASHES)) == study.BATCHES, "eight hashed reports")
    if git:
        require(study.sources(REVISION) == SOURCES, "Git snapshot")
    docs = [read(i) for i in range(study.BATCHES)]
    coverage(docs)
    require(cross_check(docs, recorded()) == set(study.signals.sources()), "all sources")
    return docs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="verify the measured revision")
    docs = all_records(**vars(cli.parse_args()))
    print(f"Checked {len(docs)} batches, {sum(len(d['visits']) for d in docs)} visits")
    print(f"Compared 128 bands and {BOTH['all']:,} trials with the earlier ZTF study")
