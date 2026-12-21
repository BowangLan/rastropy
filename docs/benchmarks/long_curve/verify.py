"""Check every visit and reconstruct the exact observed edges without retiming a fit."""

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.long_curve import run, worker

HERE = run.HERE
REVISION = "5e8f6fa8ad55a19aa2bd69db109d63775f2129c4"
HEADER = "70d68b4995f9f66974edd8b2fdf6cade2fbf3d4319e7a41ee3d88ec062e9da73"
PACKAGE = "296765be5ae8bce0ec6bb7c64fe01f9ab957fbb11dc3b60e9f8233dad0bb7ae7"
JOURNAL = HERE / "visits.jsonl"
RECORDED = "e3c89b5c116ccbae14fdb3740edcf0ba66e7f28e7d5e37f40608e5f4f5784f87"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stamp(text):
    value = datetime.fromisoformat(text)
    require(value.utcoffset() == timedelta(0), "UTC timestamp")
    return value


def header(doc, *, git=False):
    require(doc["revision"] == REVISION and doc["practice"] is False, "study identity")
    require(doc["plan"] == [list(x) for x in run.ORDERS], "measured schedule")
    require(doc["source"] == run.manifest() and len(doc["source"]) == 9, "measured files")
    host = doc["host"]
    require(host["cpus"] == [1] and host["settings"] == worker.VARIABLES, "runtime controls")
    require(
        host["files"] == challenge.FILES and host["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
        "reference implementation",
    )
    require(sha(run.canonical(doc)) == HEADER, "journal header")
    if git:
        for path, digest in doc["source"].items():
            captured = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(sha(captured) == digest, f"measured source {path}")


def order():
    return [
        (j, pos, n, arm)
        for j, (n, sequence) in enumerate(run.ORDERS)
        for pos, arm in enumerate(sequence)
    ]


def validate(raw, *, git=False, partial=False, samples=False):
    lines = raw.splitlines(keepends=True)
    require(lines and all(s.endswith(b"\n") for s in lines), "empty or incomplete line")
    docs = [json.loads(line) for line in lines]
    for line, doc in zip(lines, docs, strict=True):
        require(run.canonical(doc) == line, "encoding")
    head = docs[0]
    header(head, git=git)
    expected = order()
    require(len(expected) == 27, "nine matched triples")
    complete = len(lines) == len(expected) + 2
    rows = docs[1:-1] if complete else docs[1:]
    require(complete or (partial and len(rows) <= len(expected)), "incomplete journal")
    reference = {n: challenge.record(n)["result"] for n in challenge.PHOTOMETRY}
    if samples:
        for n, result in reference.items():
            challenge.check_result(result, n)
    pids = set()
    last = stamp(head["started"])
    for row, (index, pos, n, arm) in zip(rows, expected[: len(rows)], strict=True):
        require((row["index"], row["position"], row["n"]) == (index, pos, n), "visit sequence")
        v = row["visit"]
        run.check(v, n, arm, head["host"], reference[n])
        require(run.canonical(v["observation"]) == run.canonical(reference[n]), "observation bytes")
        require(type(v["pid"]) is int and v["pid"] not in pids, "reused PID")
        pids.add(v["pid"])
        require(type(v["kib"]) is int, "peak RSS")
        if arm != "A":
            require(sha(run.canonical(v["package"])) == PACKAGE, "native build")
        start, end = map(stamp, (v["start"], v["end"]))
        require(last <= start < end, "overlapping visits")
        last = end
    if complete:
        end = docs[-1]
        require(set(end) == {"completed", "visits", "prefix"} and end["visits"] == 27, "completion")
        require(stamp(end["completed"]) >= last, "completion time")
        require(end["prefix"] == sha(b"".join(lines[:-1])), "journal prefix")
    return dict(
        header=head,
        rows=rows,
        complete=complete,
        digest=sha(raw),
        completed=docs[-1]["completed"] if complete else None,
    )


def read(*, git=False, samples=True):
    raw = JOURNAL.read_bytes()
    require(sha(raw) == RECORDED, "public record digest")
    return validate(raw, git=git, samples=samples)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="verify the measured Git tree")
    p.add_argument("--journal", type=Path, help="audit a prefix of the measured run")
    args = p.parse_args()
    if args.journal:
        doc = validate(args.journal.read_bytes(), git=args.git, partial=True, samples=True)
    else:
        doc = read(git=args.git)
    print(
        "complete" if doc["complete"] else "incomplete", len(doc["rows"]), "visits", doc["digest"]
    )
