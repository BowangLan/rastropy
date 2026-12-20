"""Audit the matched IR measurements, frozen inputs, scores and independent replay."""

import argparse
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import (
    audit,
    check,
    convert,
    photometry,
    replay,
    sensitivity,
    signals,
    study,
)
from docs.benchmarks.infrared_survey.archive import HERE
from docs.benchmarks.record_checks import git_sources
from examples import infrared_search as app

REVISION = "76de896598353305edbd04cbc2f1e1f65252ee5b"
RUN, JOB = 50690152983, 156415299296
SOURCE = dict(
    files=330, combined="3716515130fc68c221c6da8782b6c4996d9b40a04f3cd318e7033ca1ed5f5f5c"
)
PROJECT = "https://github.com/BowangLan/rastropy"
SENSITIVITY = "4b21ad72958b23bf03614a4d6d944ae9c2fb01125867d55b37975ebbf0c85bac"


def git():
    paths = (HERE / "sources.txt").read_text().splitlines()
    record = git_sources(REVISION, study.FILES, paths)
    require(dict(files=len(record), combined=digest(canonical(record))) == SOURCE, "study sources")
    for k in study.FILES:
        if k.startswith(("examples/", "docs/")):
            require(record[k] == sha(ROOT / k), k)
    published = git_sources(
        "282d7c7ab518daa4b544e36a3b1893454c7a4a98",
        ("Cargo.toml", "Cargo.lock", "build.rs", "pyproject.toml", "uv.lock"),
        paths,
    )
    require(all(record[k] == v for k, v in published.items()), "preview package parity")


def verify(doc, labels):
    study.verify(doc, labels)
    require(not doc["smoke"] and doc["run"] == str(RUN) and doc["attempt"] == "1", "full run")
    require(doc["host"]["revision"] == REVISION and doc["sources"] == SOURCE, "source set")
    require(
        doc["inputs"]["sizes"] == [317755, 276382, 272588, 272588, 144188, 141705, 11076], "rows"
    )
    require(doc["inputs"]["fits"] == 1610, "both bands")
    require(len(doc["rounds"]) == 37 and len(doc["shuffled"]) == 100, "complete")
    for row in doc["shuffled"]:
        require(set(row["arms"]) == {"stock", "rust"}, "control pair")
    for row in doc["rounds"]:
        require(
            all(set(q) == {"digest", "rust", "timings", "kib"} for q in row["values"].values()),
            "visit",
        )
    require(len({r["outcome"]["edges"] for r in doc["shuffled"]}) == 100, "distinct partitions")
    expect = doc["scores"]["observed"]
    require(expect["n"] == 823 and expect["matched"] <= expect["candidates"], "sample")


def read(*, with_git=False):
    raw = (HERE / "full.json").read_bytes()
    require(digest(raw) == photometry.OBSERVED, "hosted file")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "canonical encoding")
    verify(doc, convert.labels(HERE))
    if with_git:
        git()
    return doc


def scalar(doc, table, *, detailed=False):
    """Rerun preparation and all chronological decisions without trusting the CSV."""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        source = folder / "epochs.fits"
        convert.build(source, *convert.source(HERE))
        parents, rows = app.read(source)
        v, m = app.prepare(parents, rows)
        if table is not None:
            v = photometry.reconstruct(v, m, rows, table)
        require(check.input_record(source, parents, rows, v, m) == doc["inputs"], "exposure inputs")
        errors = audit.check_visits(rows, v, m)
        outcome, choices, edges, states = replay.solve(v, folder / "observed.csv")
        require(outcome == doc["observed"], "observed output")
        require(canonical(choices) == canonical(doc["choices"]), "predictions")
        audit.check_predictions(v, edges, choices, states)
        if detailed:
            return v, edges, choices, states, errors
    return errors


def compare(local, doc):
    """Count changes when recomputing the photometry with another NumPy kernel."""
    a, b = local["inputs"], doc["inputs"]
    require({**a, "visits": b["visits"]} == b, "pixel inputs or visit assignment changed")
    require(local["scores"] == doc["scores"], "detector counts")
    require(local["draws"] == len(local["shuffled"]) == signals.TRIALS, "control count")
    pairs = [(local["observed"], doc["observed"])]
    pairs.extend((r, q["outcome"]) for r, q in zip(local["shuffled"], doc["shuffled"], strict=True))
    for x, y in pairs:
        require(x.keys() == y.keys(), "output keys")
        for key in ("edges", "counts", "fits"):
            require(x[key] == y[key], "fit differs")
    changes = []
    for p, q in zip(local["choices"], doc["choices"], strict=True):
        require(p[:3] == q[:3] and (p[3] is None) == (q[3] is None), "host decision")
        if p[3]:
            require(p[3][:4] == q[3][:4], "run or peak dates")
            changes.append(abs(p[3][4] - q[3][4]) / q[3][4])
    return dict(
        changed_scores=sum(d > 0 for d in changes),
        max_relative=max(changes),
        different_digests={k: sum(x[k] != y[k] for x, y in pairs) for k in pairs[0][0]},
    )


def check_sensitivity(record, doc, baseline):
    """Audit the stock comparison on all hosts, including permutations and non-candidates."""
    original = compare(baseline, doc)
    require(record["script"] == sha(HERE / "sensitivity.py"), "photometry comparison")
    require(record["replay"] == sha(HERE / "replay.py"), "solver comparison")
    require(record["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "replay versions")
    require(record["measurements"] == photometry.OBSERVED, "timed input")
    require(record["power"] == sensitivity.POWER, "conversion tables")
    require(record["baseline"] == sensitivity.BASELINE, "independent conversion")
    scores = doc["scores"]
    draws = [scores["observed"], *scores["trials"]]
    results = record["records"]
    require(len(results) == len(draws) == 1 + signals.TRIALS, "sensitivity draws")
    seen = set()
    for i, (r, metrics) in enumerate(zip(results, draws, strict=True)):
        require(r["index"] == i and r["n"] == metrics["n"] == 823, "host panel")
        require(r["changed"] == [], "mask or decision differs")
        left, right = r["masks_and_dates"]
        require(left == right and re.fullmatch("[0-9a-f]{64}", left), "decision digest")
        require(left not in seen, "reused draw")
        seen.add(left)
        require(r["shared_candidates"] == metrics["candidates"], "candidate count")
        n, d = r["score_changes"], r["max_relative"]
        require(type(n) is int and 0 <= n <= metrics["candidates"], "number of score changes")
        require(math.isfinite(d) and d >= 0 and (n == 0) == (d == 0), "relative error")
    for k in ("changed_scores", "max_relative"):
        require(
            original[k] == results[0]["score_changes" if k == "changed_scores" else k],
            "observed score change",
        )
    return dict(
        hosts_by_draw=sum(r["n"] for r in results),
        candidates=sum(r["shared_candidates"] for r in results),
        score_changes=sum(r["score_changes"] for r in results),
        max_relative=max(r["max_relative"] for r in results),
    )


def portability(doc, baseline):
    raw = (HERE / "sensitivity.json").read_bytes()
    require(digest(raw) == SENSITIVITY, "conversion replay digest")
    record = json.loads(raw)
    require(raw == canonical(record) + b"\n", "conversion replay encoding")
    return check_sensitivity(record, doc, baseline)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="check the measured Git tree")
    cli.add_argument("--scalar", action="store_true", help="audit every selection and prediction")
    cli.add_argument("--power-table", type=Path, help="use the measured NumPy flux conversion")
    cli.add_argument("--check-replay", type=Path, help="require an exact complete replay")
    cli.add_argument("--compare", type=Path, help="audit a different machine's native conversion")
    args = cli.parse_args()
    doc = read(with_git=args.git)
    print("Verified 36 timed rounds, 6 processes and 100 pairs of controls")
    if args.scalar:
        table = None
        if args.power_table:
            table = photometry.measured_table(json.loads(args.power_table.read_bytes()), doc)
        print("Scalar cross-check", scalar(doc, table))
    if args.check_replay:
        count = replay.check_replay(doc, json.loads(args.check_replay.read_bytes()))
        require(count == signals.TRIALS, "incomplete replay")
        print("All chronological and permuted inputs and outcomes matched exactly")
    if args.compare:
        print("Cross-machine comparison", compare(json.loads(args.compare.read_bytes()), doc))
