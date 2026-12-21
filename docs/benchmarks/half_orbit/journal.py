"""Verify the provenance and ordered coverage of the eclipse width checks."""

import json
import re
import subprocess
from typing import NamedTuple

from docs.benchmarks.bls_wide.verify import stamp
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.half_orbit import study as s

HEX = re.compile("[0-9a-f]{64}")


class Run(NamedTuple):
    group: str
    revision: str
    run: int
    jobs: tuple[int, ...]
    sources: str
    registry: str


KNOWN = Run(
    "known",
    "1e5fdb7317662aac9fdb328600b69e4f635274de",
    50822192281,
    (156847346112, 156847346450, 156847345751, 156847346303, 156847346430),
    "17228a647d433ddafad88ba3989ca3e6106fedbf4273bcc839f05594a5c78668",
    "85a1141c60b9ef84bd665505ae2785ba17d6c44a19753bd9d77e2682545bc32d",
)


class Case(NamedTuple):
    index: int
    case: str
    setting: str
    result: dict
    shard: int
    seconds: float

    @property
    def key(self):
        return self.index, self.case, self.setting

    @property
    def bands(self):
        return self.result["bands"]


def code(run, sources):
    """Read only paths from the frozen source list. Local files may already have changed."""
    require(digest(canonical(sources)) == run.sources, "versioned code")
    for name, expected in sources.items():
        actual = subprocess.check_output(["git", "show", f"{run.revision}:{name}"], cwd=ROOT)
        require(digest(actual) == expected, name)


def header(doc, run, shard, *, git=False):
    plan = s.sequence(run.group, shard)
    require(
        set(doc)
        == {
            "group",
            "shard",
            "practice",
            "plan",
            "started",
            "run",
            "attempt",
            "stack",
            "host",
            "sources",
        },
        "journal header",
    )
    require(
        doc["practice"] is False
        and doc["group"] == run.group
        and doc["run"] == str(run.run)
        and doc["attempt"] == "1"
        and type(doc["shard"]) is int
        and doc["shard"] == shard,
        "evaluation job",
    )
    require(canonical(doc["plan"]) == canonical(plan), "enrollment")
    reference = doc["stack"]["reference"]
    expected = dict(reference=reference, files=179, wheel=s.WHEEL, native=s.NATIVE)
    require(canonical(doc["stack"]) == canonical(expected), "wheel and library")
    require(digest(canonical(reference)) == s.snr.STACK, "reference identity")
    sources = doc["sources"]
    require(digest(canonical(sources)) == run.sources, "registered sources")
    if git:
        code(run, sources)
    host = doc["host"]
    require(
        set(host) == {"cpus", "model", "platform", "python", "revision", "environment", "schedule"}
        and host["revision"] == run.revision
        and host["python"] == reference["versions"][0]
        and host["schedule"] == sources["docs/benchmarks/development275/schedule.py"]
        and host["environment"] == ENV,
        "runtime and revision",
    )
    cpu = host["cpus"]
    platform = host["platform"]
    require(
        len(cpu) == 1
        and type(cpu[0]) is int
        and cpu[0] >= 0
        and host["model"].strip()
        and platform.startswith("Linux-")
        and "x86_64" in platform,
        "single CPU on Linux x86-64",
    )
    return plan


def decode(raw, run, shard, *, git=False):
    lines = raw.splitlines(keepends=True)
    docs = [json.loads(x) for x in lines]
    require(
        len(docs) >= 2 and all(canonical(r) + b"\n" == x for x, r in zip(lines, docs, strict=True)),
        "canonical journal",
    )
    start, end = docs[0], docs[-1]
    plan = header(start, run, shard, git=git)
    require(len(lines) == 2 + 2 * len(plan), "every launch and result")
    seal = dict(completed=len(plan), prefix=digest(b"".join(lines[:-1])), finished=end["finished"])
    require(canonical(end) == canonical(seal), "journal seal")
    last, kib = stamp(start["started"]), 0
    cases = []
    for i, (index, case, setting) in enumerate(plan):
        launch, result = docs[2 * i + 1 : 2 * i + 3]
        fields = dict(
            position=i, index=index, case=case, setting=setting, started=launch["started"]
        )
        require(canonical(launch) == canonical(fields), "launch order")
        require(
            set(result)
            == {
                "position",
                "input",
                "original",
                "bands",
                "validation_cpu_ns",
                "kib",
                "finished",
            }
            and type(result["position"]) is int
            and result["position"] == i,
            "result fields",
        )
        for k in ("input", "original"):
            require(HEX.fullmatch(result[k]), k)
        begin, done = stamp(launch["started"]), stamp(result["finished"])
        seconds = (done - begin).total_seconds()
        cpu = result["validation_cpu_ns"]
        require(type(cpu) is int and 0 < cpu <= (seconds * 1.015 + 0.025) * 1e9, "process cost")
        require(type(result["kib"]) is int and result["kib"] >= max(1, kib), "high-water RSS")
        require(last <= begin < done, "case order")
        last, kib = done, result["kib"]
        cases.append(Case(index, case, setting, result, shard, seconds))
    require(last <= stamp(end["finished"]), "journal endpoint")
    return start, cases


def check_origin(run, shard, origin, raw):
    stem = f"{run.group}{shard}.jsonl"
    require(
        set(origin) == {"name", "run", "revision", "job", "artifact", "archive", "files"}
        and origin["name"] == f"limited-{run.group}-{shard}"
        and origin["revision"] == run.revision
        and origin["run"] == run.run
        and origin["job"] == run.jobs[shard]
        and HEX.fullmatch(origin["archive"])
        and type(origin["artifact"]) is int
        and origin["artifact"] > 0
        and origin["files"] == {stem: digest(raw)},
        "hosted job and sealed record",
    )


def inventory(run):
    path = s.HERE / (run.group + ".json")
    require(sha(path) == run.registry, "job registry")
    origin = json.loads(path.read_bytes())
    n = s.PARTS[run.group]
    require(len(origin) == len(run.jobs) == n, "all allocations")
    for k in ("job", "artifact", "archive"):
        require(len({r[k] for r in origin}) == n, "distinct " + k)
    return origin


def read(run, *, git=False):
    records, jobs = {}, []
    for shard, origin in enumerate(inventory(run)):
        file = s.HERE / "evidence" / f"{run.group}{shard}.jsonl"
        raw = file.read_bytes()
        check_origin(run, shard, origin, raw)
        head, cases = decode(raw, run, shard, git=git and shard == 0)
        jobs.append(head)
        for case in cases:
            require(case.key not in records, "duplicate measurement")
            records[case.key] = case
    return records, jobs
