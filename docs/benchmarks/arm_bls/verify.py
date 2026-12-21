"""Check the two ARM64 experiments against their original inputs and installed binaries."""

import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from docs.benchmarks.arm_bls import run, study
from docs.benchmarks.astropy8_cost import verify as previous
from docs.benchmarks.astropy8_cost import worker
from docs.benchmarks.astropy8_replay import probe
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.record_checks import git_sources

REVISION = "6d8a25ef2e84129b116ddec75e820c4e47de8886"
SOURCES = "d2ae7d3c657000ac6a692f634a47d082d0311a799b9a4235cc2720847c89ba42"
RUN = 50739137288
JOBS = {"arm": 156570060694, "apple": 156570060393}
FILES = ("api7.json", "api8.json", "journal.jsonl")
INVENTORY = "1dacd92ee28d3455fb4fad1209b3d69dc597ae443c1fb012b6ad985670900976"
HERE = study.HERE
REFERENCE = HERE.parent / "astropy8_replay"


def stamp(value):
    time = datetime.fromisoformat(value)
    require(time.utcoffset() == timedelta(0), "UTC stamps")
    return time


def canonical(raw):
    item = json.loads(raw)
    require(study.previous.canonical(item) == raw, "unique keys and canonical encoding")
    return item


def sources(manifest, git):
    require(len(manifest) == 379 and study.previous.digest(manifest) == SOURCES, "source tree")
    package = sorted(set(manifest) - set(study.FILES))
    require(len(package) == 308 and "rust/src/bls/unit/arm.rs" in package, "candidate files")
    if git:
        require(manifest == git_sources(REVISION, study.FILES, package), "recorded revision")


def binaries(head, label, practice):
    host = head["host"]
    checks = head["checks"]
    study.previous.check_environment(host)
    study.gate(checks, host, practice)
    metadata = json.loads((REFERENCE / f"{label}312.json").read_bytes())
    require(host["label"] == label and host["system"] == metadata["system"], "operating system")
    require(host["machine"] == metadata["machine"], "architecture")
    target = probe.ARCH[host["system"], host["machine"]]
    index = json.loads((REFERENCE / "wheels.json").read_bytes())
    require(set(host["modules"]) == set(worker.MODULES), "loaded modules")
    for key in worker.MODULES[:3]:
        path = key.replace(".", "/") + ".py"
        require(host["modules"][key] == index[study.previous.AP][target]["sources"][path], key)
    require(host["modules"][worker.MODULES[3]] == metadata["binary"], "reference solver")
    require(set(head["binaries"]) == {"preview", "rust"}, "two builds")
    preview, current = (head["binaries"][key] for key in ("preview", "rust"))
    expected = dict(native=metadata["engine"], build=metadata["build"])
    receipt = dict(name=metadata["wheel"], sha=metadata["wheel_sha256"], installed=18)
    require(preview == dict(wheel=receipt, engine=expected), "published wheel and extension")
    wheel = current["wheel"]
    require(
        wheel["name"].startswith(f"rastropy-{study.previous.EDITION}-cp312-cp312-")
        and wheel["name"].endswith(".whl")
        and wheel["installed"] == 18
        and re.fullmatch("[0-9a-f]{64}", wheel["sha"]),
        "installed candidate",
    )
    for key, row in checks.items():
        require(row["solver"] == index[row["astropy"]][target]["binary"], "Astropy binary")
        require(re.fullmatch("[0-9a-f]{64}", row["native"]), "extension digest")
        build = {**metadata["build"], "crate_version": row["edition"]}
        require(row["build"] == build, "release flags")
        require(row["objectives"]["snr"]["seed"] == 3902026, "differential corpus seed")
        if key == "8":
            engine = dict(native=row["native"], build=build)
            require(current["engine"] == engine, "checked candidate")
    require(checks["7"]["native"] != checks["8"]["native"], "separate builds")
    if not practice:
        require(wheel["sha"] != receipt["sha"], "candidate wheel")
        require(current["engine"]["native"] != expected["native"], "candidate extension")


def visits(raw, label, checks, *, git=False, practice=False):
    plan = study.schedule(practice)
    n = len(study.ARMS) * len(plan)
    lines = raw.splitlines(keepends=True)
    require(len(lines) == 2 * n + 3, "complete journal")
    head, *events, tail = map(canonical, lines)
    require(head["practice"] is practice and head["plan"] == plan, "registered design")
    require(head["checks"] == checks, "independent gate files")
    require(tail["prefix"] == hashlib.sha256(b"".join(lines[:-1])).hexdigest(), "journal prefix")
    require(tail["visits"] == n, "visit count")
    if not practice:
        require(label in JOBS and head["revision"] == REVISION, "revision")
        require((head["run"], head["attempt"]) == (str(RUN), "1"), "workflow")
        sources(head["sources"], git)
    binaries(head, label, practice)
    second = events.pop(2)
    require(set(second) == {"science"}, "first reference output")
    result = second["science"]
    study.previous.check_result("j1637", result, practice)
    science = study.previous.digest(result)
    last = stamp(head["started"])
    seen = set()
    rounds = []
    for cycle, order in enumerate(plan):
        row = {}
        for position, arm in enumerate(order):
            i = cycle * len(order) + position
            start, finish = events[2 * i : 2 * i + 2]
            require(start == dict(start=start["start"], round=cycle, index=i, arm=arm), "launch")
            record = finish["record"]
            require(finish == dict(index=i, record=record, finish=finish["finish"]), "completion")
            run.validate(head, i, arm, record, seen)
            require(record["science"] == science, "periodogram and membership")
            before, after = stamp(start["start"]), stamp(finish["finish"])
            begin, end = stamp(record["start"]), stamp(record["end"])
            require(last <= before <= begin < end <= after, "sequential visits")
            require(record["wall"] <= (end - begin).total_seconds() * 1e9 + 1000, "wall enclosure")
            last = after
            row[arm] = record
        rounds.append(row)
    require(last <= stamp(tail["finished"]), "closing timestamp")
    return dict(
        head=head,
        tail=tail,
        result=result,
        warmup=rounds[0],
        rounds=rounds[1:],
        estimates={} if practice else study.summarize(rounds[1:]),
    )


def check(folder, label, *, git=False, practice=False):
    checks = {k: canonical((folder / f"api{k}.json").read_bytes()) for k in ("7", "8")}
    return visits(
        (folder / "journal.jsonl").read_bytes(), label, checks, git=git, practice=practice
    )


def earlier(label):
    """Check the earlier observation record without reusing any timing."""
    index = previous.HERE / "downloads.json"
    require(sha(index) == previous.INVENTORY, "earlier archive")
    name = "j1637/journal.jsonl"
    path = previous.HERE / label / name
    require(sha(path) == json.loads(index.read_bytes())[label]["files"][name], "earlier search")
    return canonical(path.read_bytes().splitlines(keepends=True)[1])["science"]


def differences(result, reference):
    """Include every result field, including layout and host-dependent timestamp digests."""
    left, right = result["sha256"], reference["sha256"]
    require(set(left) == set(right), "output fields")
    return sorted(
        [k for k in left if left[k] != right[k]]
        + [
            k
            for k in result.keys() | reference.keys()
            if k != "sha256"
            and (k not in result or k not in reference or result[k] != reference[k])
        ]
    )


def load(*, git=False):
    path = HERE / "downloads.json"
    require(sha(path) == INVENTORY, "archive manifest")
    index = json.loads(path.read_bytes())
    require(set(index) == set(JOBS), "both hosts")
    records = {}
    for label, job in JOBS.items():
        item = index[label]
        require(item["job"] == job and item["run"] == RUN, "archive job")
        require(set(item["files"]) == set(FILES), "archive members")
        for name, digest in item["files"].items():
            require(sha(HERE / label / name) == digest, f"artifact {label}/{name}")
        records[label] = check(HERE / label, label, git=git)
        require(not differences(records[label]["result"], earlier(label)), "earlier local output")
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--host", choices=tuple(JOBS))
    cli.add_argument("--folder", type=Path)
    args = cli.parse_args()
    if args.host:
        data = {args.host: check(args.folder or HERE / args.host, args.host, git=args.git)}
    else:
        require(args.folder is None, "use --host for a single archive")
        data = load(git=args.git)
    for label, item in data.items():
        print(label, item["head"]["host"]["cpu"], item["estimates"]["cpu"])
