"""Check the WISE history journal and reconstruct all decisions from the archived fits."""

import argparse
import json
import lzma
import subprocess
import tempfile
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path
from statistics import median

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_alerts.verify import stamp
from docs.benchmarks.infrared_survey.check import arrays
from docs.benchmarks.record_checks import paired
from docs.benchmarks.wise_history import audit, study
from examples import wise_history as app
from examples.neowise_blocks import prior

REVISION = "b28eed9b64dc3e6362753b3039da5255dca62ac2"
RUN = 50837628815
RECORD = "2eba016eb42b7bbf811ac52fa71f02b901ae1b051ddbfb9041fb1616a6f5cbd1"
FILES = {"journal.jsonl", "edges.json.xz", "plain.csv", "astropy.csv"}


def origin(entry):
    require(entry["run"] == RUN and entry["revision"] == REVISION, "source run")
    require(entry["name"] == "wise-history", "artifact label")
    require(study.HEX.fullmatch(entry["archive"]), "archive digest")
    for key in ("job", "artifact"):
        require(type(entry[key]) is int and entry[key] > 0, key)
    require(set(entry["files"]) == FILES, "artifact contents")
    for value in entry["files"].values():
        require(study.HEX.fullmatch(value), "file digest")


def sources(head, git):
    require(head["sources"] == study.sources(), "measured inputs and sources")
    if git:
        for path, expected in head["sources"].items():
            raw = subprocess.check_output(["git", "show", REVISION + ":" + path], cwd=ROOT)
            require(digest(raw) == expected, "committed " + path)


def balance(rounds):
    arms = Counter(study.ARMS)
    pairs = Counter(permutations(study.ARMS, 2))
    require(len(rounds) == 12, "all scored rounds")
    for i in (0, 6):
        group = rounds[i : i + 6]
        require(all(Counter(list(r)) == arms for r in group), "complete rounds")
        require(all(Counter(col) == arms for col in zip(*group, strict=True)), "positions")
        require(Counter(p for row in group for p in pairwise(row)) == pairs, "predecessors")


def journal(raw, *, practice=False):
    lines = raw.splitlines(keepends=True)
    plan = study.schedule(practice)
    require(len(lines) == 2 * len(plan) + 2, "complete journal")
    records = [json.loads(line) for line in lines]
    require(
        all(canonical(r) + b"\n" == line for r, line in zip(records, lines, strict=True)),
        "canonical journal",
    )
    head, seal = records[0], records[-1]
    require(head["practice"] is practice, "run mode")
    require(canonical(head["plan"]) == canonical(plan), "visit sequence")
    if not practice:
        require(
            head["host"]["revision"] == REVISION
            and head["run"] == str(RUN)
            and head["attempt"] == "1",
            "hosted job",
        )
    study.check_head(head)
    require(
        set(seal) == {"count", "prefix", "finished"}
        and type(seal["count"]) is int
        and seal["count"] == len(plan)
        and seal["prefix"] == digest(b"".join(lines[:-1])),
        "journal seal",
    )
    last = stamp(head["started"])
    reference, seen, checks, visits, rounds = {}, set(), {}, [], []
    for i, (mark, arm) in enumerate(plan):
        launch, stop = records[2 * i + 1 : 2 * i + 3]
        require(
            canonical(launch)
            == canonical(dict(index=i, round=mark, arm=arm, started=launch["started"]))
            and set(stop) == {"index", "completed", "record"}
            and type(stop["index"]) is int
            and stop["index"] == i,
            "worker order",
        )
        start, end = stamp(launch["started"]), stamp(stop["completed"])
        require(last <= start < end, "nonoverlapping workers")
        last = end
        item = stop["record"]
        require(type(item["round"]) is int, "round number")
        study.validate(head, item, i, seen, reference)
        if mark < 0:
            checks[arm] = item
            continue
        t = item["timings"]
        require(t["wall"] <= (end - start).total_seconds() * 1e9 + 1000, "worker duration")
        visits.append(
            dict(
                index=i,
                round=mark,
                arm=arm,
                started=launch["started"],
                finished=stop["completed"],
                pid=item["pid"],
                kib=item["kib"],
                **t,
            )
        )
        if mark:
            if len(rounds) < mark:
                rounds.append({})
            rounds[-1][arm] = dict(kib=item["kib"], **t)
    require(last <= stamp(seal["finished"]), "finish")
    require(len(seen) == len(plan) and list(checks) == list(study.CHECKS), "all checks")
    if not practice:
        balance(rounds)
    return head, checks, visits, rounds


def reconstruct(v, data, checks):
    """Recalculate both baselines, classify, regenerate the CSV and check the independent audit."""
    edges = data["edges.json.xz"]
    require(digest(edges) == checks["astropy"]["archive"], "archived Astropy edges")
    raw = lzma.decompress(edges)
    values = json.loads(raw)
    require(canonical(values) == raw, "canonical boundaries")
    calls = [
        [arrays(v.times[a:j], y[a:j], s[a:j]), dict(fitness="measures", ncp_prior=prior(j - a))]
        for _, a, j in audit.indices(v)
        for y, s in zip(v.flux, v.errors, strict=True)
    ]
    require(digest(canonical(calls)) == checks["astropy"]["prefixes"], "observed prefixes")
    answers = []
    for key, histories in (
        ("plain", app.fit(v, None)),
        ("astropy", audit.encoded(v, values)),
    ):
        bases, updates = app.compare(v, histories)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / (key + ".csv")
            app.save(output, updates)
            require(output.read_bytes() == data[output.name], "identical decisions")
            sig = audit.fingerprint(v, histories, bases, updates, output, detailed=True)
        require(sig == checks[key]["result"], "baselines and decisions")
        answers.append((bases, updates))
    return answers


def costs(rounds):
    results = {}
    for arm in ("direct", "scope"):
        fields = ("astropy", "astropy_repeat", arm, arm + "_repeat")
        results[arm] = {
            stage: {
                clock: paired(
                    rounds, study.SEED, fields, clock if stage == "total" else stage + "_" + clock
                )
                for clock in study.CLOCKS
            }
            for stage in ("total", *study.STAGES)
        }
    rss = {}
    for arm in study.ARMS:
        values = [r[arm]["kib"] for r in rounds]
        rss[arm] = dict(median=median(values) / 1024, peak=max(values) / 1024)
    return dict(comparisons=results, rss=rss)


def read(folder=None, *, git=False):
    if folder is None:
        folder = study.HERE / "evidence"
        raw = (study.HERE / "record.json").read_bytes()
        require(digest(raw) == RECORD, "publication index")
    else:
        raw = (folder / "origin.json").read_bytes()
    entry = json.loads(raw)
    origin(entry)
    data = {}
    for filename, fingerprint in entry["files"].items():
        raw = (folder / filename).read_bytes()
        require(digest(raw) == fingerprint, "archived " + filename)
        data[filename] = raw
    head, checks, visits, rounds = journal(data["journal.jsonl"])
    sources(head, git)
    v = search.visits()
    require(head["input"] == study.calendar.identity(v), "paired visits")
    return (
        v,
        reconstruct(v, data, checks),
        dict(head=head, checks=checks, visits=visits, **costs(rounds)),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path)
    cli.add_argument("--git", action="store_true")
    v, answers, report = read(**vars(cli.parse_args()))
    for key, check in report["checks"].items():
        print(key, check["result"]["alerts"], check["result"]["boundaries"])
    print(json.dumps(report["comparisons"], indent=2))
