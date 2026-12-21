"""Use the original studies' estimators, control checks, clocks and cohort definitions."""

import json
from pathlib import Path

from docs.benchmarks.bls_screen import analysis as binaries
from docs.benchmarks.bls_screen import verify as binary_checks
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_budget import analysis as field
from docs.benchmarks.eclipse_budget import verify as field_checks
from docs.benchmarks.gaussian_pruning import report as kepler
from docs.benchmarks.gaussian_pruning import verify as kepler_checks
from docs.benchmarks.infrared_survey import analysis as wise
from docs.benchmarks.infrared_survey import verify as wise_checks
from docs.benchmarks.record_checks import qualify
from docs.benchmarks.sparse_dispatch import verify as simulation
from scripts import workflow_charts

HERE = Path(__file__).resolve().parent
CLOCKS = ("cpu", "wall")


def record(stock, rust, point, controls):
    ratio = point["ratio"]
    require(0 < rust < stock, "time ordering")
    require(qualify(ratio, controls) == point["decision"] == "Faster", "repeat check")
    return dict(astropy=stock, rastropy=rust, ratio=ratio, checks=controls)


def medians(result):
    return record(
        result["median"]["stock"],
        result["median"]["rust"],
        result,
        [result["checks"][k] for k in ("stock", "rust")],
    )


def survey(grid):
    return record(
        *(grid["sums"][k]["work"] / 1e9 for k in ("stock_all", "rust_all")),
        grid["policies"]["all"],
        [grid["controls"][k] for k in ("stock_all", "rust_all")],
    )


def systems(grid):
    return record(
        grid["seconds"]["stock"],
        grid["seconds"]["rust"],
        grid["sum"]["scores"]["stock"],
        [grid["sum"]["controls"][k] for k in ("stock", "rust")],
    )


def synthetic(sample, clock):
    point = sample["pairs"]["current"][clock]
    return record(
        *(sample["seconds"][k][clock] for k in ("stock", "rust")),
        point,
        [point["checks"][k] for k in ("stock", "rust")],
    )


def snapshot(*, git=False):
    clusters = field_checks.all_records(git=git)
    field_checks.coverage(clusters)
    groups = field.blocks(clusters)
    a = {k: field.statistics(groups, k) for k in CLOCKS}
    b = binaries.summary(binaries.targets(binary_checks.all_records(git=git)))
    c = wise.speed(wise_checks.read(with_git=git))["stats"]["direct"]
    if git:
        simulation.verify_git()
    d = simulation.analyze(simulation.read("super"))
    require(d["size"] == 2_000_000 and d["counts"]["edges"] == 7_338_268, "synthetic source count")
    e = kepler.summaries(kepler_checks.all_records(git=git))["gj1243"]["clocks"]
    studies = {}
    for name, source, clock, times in (
        ("eclipse_budget", field_checks, "cpu", {k: survey(a[k]) for k in CLOCKS}),
        ("bls_screen", binary_checks, "cpu", {k: systems(b[k]) for k in CLOCKS}),
        ("infrared_survey", wise_checks, "wall", {k: medians(c[k]) for k in CLOCKS}),
        ("sparse_dispatch", simulation, "wall", {k: synthetic(d, k) for k in CLOCKS}),
        ("gaussian_pruning", kepler_checks, "cpu", {k: medians(e[k]["current"]) for k in CLOCKS}),
    ):
        studies[name] = dict(revision=source.REVISION, run=source.RUN, clock=clock, **times)
    projects = []
    for p in workflow_charts.projects():
        eligible = p["name"] not in workflow_charts.LIMITED
        qualifies = eligible and p["stable"] and p["low"] >= 100
        projects.append(dict(**p, eligible=eligible, qualifies=qualifies))
    require(len(projects) == 10 and sum(p["qualifies"] for p in projects) == 1, "project ledger")
    return dict(searches=studies, projects=projects)


def encode(payload):
    return (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode()
