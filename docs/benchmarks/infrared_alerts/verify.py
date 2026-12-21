"""Verify the archived single-visit reports before computing any recovery or cost comparison."""

import argparse
import json
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import audit, search, study
from docs.benchmarks.infrared_controls.verify import costs

EVIDENCE = search.HERE / "evidence"
RECORD = "d2a19f9822fefc1b0cd3f38abfa3ba2f50ea7b0d91213c1379c498b097e334aa"


def publication():
    """Bind the recorded run, launch revision and all three uploaded files together."""
    raw = (search.HERE / "record.json").read_bytes()
    require(digest(raw) == RECORD, "publication record")
    doc = json.loads(raw)
    files = doc["files"]
    require(files["journal.jsonl"] == doc["journal"], "journal pin")
    require(files["rust.json.xz"] == files["stock.json.xz"], "solver agreement")
    return doc


def stamp(value):
    result = datetime.fromisoformat(value)
    require(result.utcoffset() == timedelta(), "UTC time")
    return result


def journal(raw, *, practice):
    lines = raw.splitlines(keepends=True)
    order = study.prior.schedule(practice)
    require(len(lines) == 2 * len(order) + 2, "complete journal")
    records = [json.loads(line) for line in lines]
    require(
        all(canonical(r) + b"\n" == x for r, x in zip(records, lines, strict=True)),
        "canonical JSON lines",
    )
    head, seal = records[0], records[-1]
    require(head["practice"] is practice, "run mode")
    study.calendar.check_header(head)
    require(seal["count"] == len(order) and seal["prefix"] == digest(b"".join(lines[:-1])), "seal")
    seen, reference = set(), {}
    rounds, visits = [], []
    last = stamp(head["started"])
    for i, (mark, arm) in enumerate(order):
        launch, done = records[2 * i + 1 : 2 * i + 3]
        require(
            launch["index"] == done["index"] == i
            and launch["round"] == mark
            and launch["arm"] == arm,
            "worker order",
        )
        start, end = stamp(launch["start"]), stamp(done["completed"])
        require(last <= start < end, "nonoverlap")
        last = end
        item = done["record"]
        study.validate(head, item, mark, arm, seen, reference)
        if mark < 0:
            continue
        t = item["timings"]
        require(t["wall"] <= (end - start).total_seconds() * 1e9 + 1000, "elapsed enclosure")
        visits.append(
            dict(
                index=i,
                round=mark,
                arm=arm,
                start=launch["start"],
                finished=done["completed"],
                pid=item["pid"],
                kib=item["kib"],
                **t,
            )
        )
        if mark > 0:
            if mark > len(rounds):
                rounds.append({})
            rounds[-1][arm] = dict(kib=item["kib"], **t)
    require(last <= stamp(seal["finished"]), "finish")
    require(
        len(rounds) == (0 if practice else 8)
        and all(set(r) == set(study.prior.ARMS) for r in rounds),
        "complete rounds",
    )
    return head, reference, visits, rounds


def sources(head, git):
    require(head["sources"] == study.sources(head["practice"]), "source and data fingerprints")
    if git:
        rev = head["host"]["revision"]
        require(re.fullmatch("[a-f0-9]{40}", rev), "measured revision")
        for name, expected in head["sources"].items():
            data = subprocess.check_output(["git", "show", rev + ":" + name], cwd=ROOT)
            require(digest(data) == expected, name)


def read(folder=EVIDENCE, *, practice=False, git=False, refit=False, revision=None, checksum=None):
    raw = (folder / "journal.jsonl").read_bytes()
    if not practice:
        if revision is None and checksum is None:
            pinned = publication()
            revision, checksum = pinned["revision"], pinned["journal"]
        require(checksum == digest(raw), "journal digest")
    head, reference, visits, rounds = journal(raw, practice=practice)
    if not practice:
        require(head["host"]["revision"] == revision, "source revision")
    sources(head, git)
    v = search.visits(practice)
    before = study.calendar.identity(v)
    require(before == head["input"], "archived observations")
    encoded = (folder / "stock.json.xz").read_bytes()
    require(digest(encoded) == reference["archive"], "reference fits")
    rust = folder / "rust.json.xz"
    if rust.exists():
        require(rust.read_bytes() == encoded, "different Rust fits")
    r = audit.reconstruct(v, encoded, reference["raw"], refit=refit)
    require(before == study.calendar.identity(v), "paired inputs mutated")
    require(audit.fingerprint(r) == reference["result"], "replayed fit")
    return dict(
        header=head,
        reference=reference,
        paired=v,
        result=r,
        visits=visits,
        costs=costs(rounds) if rounds else {},
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=EVIDENCE)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--refit", action="store_true")
    cli.add_argument("--practice", action="store_true")
    cli.add_argument("--revision")
    cli.add_argument("--checksum")
    record = read(**vars(cli.parse_args()))
    print(json.dumps({name: record[name] for name in ("reference", "costs")}, sort_keys=True))
