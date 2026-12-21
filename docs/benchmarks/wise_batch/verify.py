"""Verify a complete batch-review experiment before accepting any timings."""

import argparse
import csv
import io
import json
import math
import subprocess
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path
from statistics import median

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts.verify import stamp
from docs.benchmarks.record_checks import paired
from docs.benchmarks.wise_batch import study

REVISION = "7886f296b7b6b1925f7932868c8e4882a3754941"
RUN = 50800825752
RECORD = "e3376fa3ae0665f2412cf311c0ccdbd2817408a1b1f308e336cd8031acce0e29"
EVIDENCE = study.HERE / "evidence"
CLOCKS = ("cpu", "wall")
STAGES = (*study.STAGES, "total")
CONTRASTS = {
    "batch_rust": ("rust", "rust_batch"),
    "batch_stock": ("astropy", "astropy_batch"),
    "solver": ("astropy", "rust"),
    "solver_batch": ("astropy_batch", "rust_batch"),
    "both": ("astropy", "rust_batch"),
}


def publication():
    raw = (study.HERE / "records.json").read_bytes()
    require(digest(raw) == RECORD, "publication index")
    entries = json.loads(raw)
    require(list(entries) == list(study.GROUPS), "two published groups")
    for field in ("job", "artifact", "archive"):
        require(len({r[field] for r in entries.values()}) == 2, "separate " + field)
    return entries


def origin(group, entry):
    require(entry["run"] == RUN and entry["revision"] == REVISION, "source run")
    require(entry["name"] == "wise-batch-" + group, "artifact label")
    require(study.HEX.fullmatch(entry["archive"]), "archive digest")
    for key in ("job", "artifact"):
        require(type(entry[key]) is int and entry[key] > 0, key)
    names = {"journal.jsonl"} | ({"hosts.csv"} if group == "hosts" else set())
    require(set(entry["files"]) == names, "artifact contents")
    for value in entry["files"].values():
        require(study.HEX.fullmatch(value), "file digest")


def sources(head, git):
    require(head["sources"] == study.sources(), "measured inputs and sources")
    if git:
        for path, expected in head["sources"].items():
            raw = subprocess.check_output(["git", "show", REVISION + ":" + path], cwd=ROOT)
            require(digest(raw) == expected, "committed " + path)


def balance(rounds, blocks):
    arms = Counter(study.ARMS)
    pairs = Counter(permutations(study.ARMS, 2))
    require(len(rounds) == 8 * blocks, "complete scored rounds")
    for block in range(blocks):
        rows = [list(r) for r in rounds[block * 8 : block * 8 + 8]]
        require(all(Counter(row) == arms for row in rows), "round arms")
        require(all(Counter(col) == arms for col in zip(*rows, strict=True)), "positions")
        require(Counter(p for row in rows for p in pairwise(row)) == pairs, "predecessors")


def journal(group, raw, *, practice=False):
    lines = raw.splitlines(keepends=True)
    plan = study.schedule(group, practice)
    require(len(lines) == 2 * len(plan) + 2, "complete journal")
    records = [json.loads(line) for line in lines]
    require(
        all(canonical(r) + b"\n" == line for r, line in zip(records, lines, strict=True)),
        "canonical encoding",
    )
    head, seal = records[0], records[-1]
    require(head["practice"] is practice and head["group"] == group, "run mode")
    require(canonical(head["plan"]) == canonical(plan), "visit sequence")
    if not practice:
        require(
            head["host"]["revision"] == REVISION
            and head["run"] == str(RUN)
            and head["attempt"] == "1",
            "recorded job",
        )
    study.check_head(head)
    require(
        set(seal) == {"count", "prefix", "finished"}
        and type(seal["count"]) is int
        and seal["count"] == len(plan)
        and seal["prefix"] == digest(b"".join(lines[:-1])),
        "journal seal",
    )
    base = {"host", "runtime", "package", "input", "arm", "round", "pid", "result", "warnings"}
    last = stamp(head["started"])
    reference, seen, visits, rounds = {}, set(), [], []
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
        expected = base | ({"dispatch"} if mark < 0 else {"timings", "kib"})
        require(set(item) == expected and type(item["round"]) is int, "worker fields")
        study.validate(head, item, i, seen, reference)
        if mark < 0:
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
    require(len(seen) == len(plan), "all process identities")
    if not practice:
        balance(rounds, study.GROUPS[group])
    return head, reference, visits, rounds


def candidates(raw):
    rows = list(csv.reader(io.StringIO(raw.decode("ascii"))))
    require(rows[0] == ["parent", "visits", "passes", "kind", "date", "score"], "CSV fields")
    rows = rows[1:]
    require(len(rows) == len({r[0] for r in rows}) == 276, "distinct alerts")
    require(Counter(r[3] for r in rows) == {"run": 238, "review": 38}, "alert categories")
    for parent, n, passed, kind, date, score in rows:
        require(int(parent) > 0 and int(n) >= 2 and passed in ("0", "1"), "alert source")
        require(math.isfinite(float(date)) and math.isfinite(float(score)), "alert values")
    return rows


def costs(rounds):
    """All contrasts use the same whole-round resamples in both clocks."""
    comparisons = {}
    for key, (a, b) in CONTRASTS.items():
        fields = (a, a + "_repeat", b, b + "_repeat")
        comparisons[key] = {
            stage: {
                clock: paired(
                    rounds, study.SEED, fields, clock if stage == "total" else stage + "_" + clock
                )
                for clock in CLOCKS
            }
            for stage in STAGES
        }
    rss = {}
    for a in study.ARMS:
        values = [r[a]["kib"] for r in rounds]
        rss[a] = dict(median=median(values) / 1024, peak=max(values) / 1024)
    return dict(comparisons=comparisons, rss=rss)


def read(group, *, git=False, folder=None):
    require(group in study.GROUPS, "study group")
    if folder is None:
        folder = EVIDENCE / group
        entry = publication()[group]
    else:
        entry = json.loads((folder / "origin.json").read_bytes())
    origin(group, entry)
    data = {}
    for filename, fingerprint in entry["files"].items():
        raw = (folder / filename).read_bytes()
        require(digest(raw) == fingerprint, "archived " + filename)
        data[filename] = raw
    head, answer, visits, rounds = journal(group, data["journal.jsonl"])
    sources(head, git)
    if group == "hosts":
        require(answer["csv"] == entry["files"]["hosts.csv"], "worker CSV")
        candidates(data["hosts.csv"])
    else:
        require(head["input"] == study.calendar.identity(study.search.visits()), "matched pairs")
    return dict(
        origin=entry, head=head, result=answer, visits=visits, rounds=rounds, **costs(rounds)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=study.GROUPS)
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--folder", type=Path, help="Unpublished folder including origin.json")
    item = read(**vars(parser.parse_args()))
    print(len(item["visits"]), "warm and scored visits", item["result"])
    for k, details in item["comparisons"].items():
        for clock, r in details["total"].items():
            print(k, clock, r["decision"], r["median"], r["checks"], r["ratio"])
