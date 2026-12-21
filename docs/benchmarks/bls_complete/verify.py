"""Verify the original machine allocations, complete visits and external Astropy answers."""

import argparse
import json
from pathlib import Path

from docs.benchmarks.bls_complete import reference, study
from docs.benchmarks.bls_wide import verify as pilot
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection.verify import BUILD

REVISION = "d201c7f052232023ec630c3dbac08a110137a917"
RUN = 50807644294
JOBS = (156797371600, 156797371583, 156797371533, 156797371082, 156797371851)
SOURCES = dict(count=393, digest="c19132f014180e3c3bfccf812025086df334e7932d6e5a97a42cf1ab96b8daa2")
RECORD = "875b2d095bbb552ea2e6ab9d21b8c7f7c2a68e6c07de466ccdf64e0e61c52e47"
FILES = {"hardware.json", "native.txt", "journal.jsonl"}
FIELDS = {
    "index",
    "setting",
    "arm",
    "pid",
    "host",
    "stack",
    "build",
    "native",
    "wide",
    "timings",
    "routes",
    "kib",
    "warnings",
    "outcome",
}


def hardware(raw, practice=False, *, run=RUN):
    # Reuse the pilot's validation of flags and host details. Pin this run separately.
    h = pilot.hardware(raw, practice=True)
    if not practice:
        require(h["run"] == str(run) and h["attempt"] == "1", "measurement job")
    return h


def journal(raw, probe, shard, sources, *, practice=False):
    lines = raw.splitlines(keepends=True)
    order = study.schedule(shard, practice)
    require(len(lines) == 2 * len(order) + 2, "complete journal")
    h, *events, seal = map(json.loads, lines)
    require(
        raw == b"".join(canonical(row) + b"\n" for row in (h, *events, seal)), "canonical stream"
    )
    require(
        h["practice"] is practice and h["shard"] == shard and probe.items() <= h.items(),
        "allocation",
    )
    study.check_head(h)
    if not practice:
        require(h["sources"] == SOURCES and h["host"]["revision"] == REVISION, "measured revision")
        require(sources is not None, "independent Astropy results required")
    last = pilot.stamp(h["started"])
    builds, seen, dense, results, visits = {}, {}, {}, {}, []
    pids = set()
    for i, (star, setting, arm) in enumerate(order):
        begin, end = events[2 * i : 2 * i + 2]
        tag = (star, setting)
        launch = dict(index=i, star=star, setting=setting, arm=arm, started=begin["started"])
        require(canonical(launch) == canonical(begin), "launch order")
        expected = {"index", "completed", "visit"}
        if tag not in results:
            expected.add("science")
        require(
            set(end) == expected and type(end["index"]) is int and end["index"] == i,
            "output record",
        )
        a, b = pilot.stamp(begin["started"]), pilot.stamp(end["completed"])
        require(last <= a < b, "visit overlap")
        last = b
        if "science" in end:
            doc = end["science"]
            if practice:
                require(arm == "stock", "rehearsal reference")
                study.check_science(doc, star, setting, True)
            else:
                require(canonical(doc) == canonical(sources[tag]), "Astropy reference")
            dense[tag] = sum(x[1] for x in doc["counts"].values())
            results[tag] = digest(canonical(doc))
        visit = end["visit"]
        require(set(visit) == FIELDS, "visit fields")
        study.validate(h, visit, i, pids, results[tag], dense[tag])
        if arm != "stock":
            build = dict(visit["build"])
            require(build.pop("jackknife_variance_lanes") in (4, 8), "lanes")
            require(digest(canonical(build)) == BUILD, "build options")
            require(builds.setdefault("shared", visit["build"]) == visit["build"], "fixed build")
        wall = sum(cost["wall"] for cost in visit["timings"].values())
        require(wall <= (b - a).total_seconds() * 1e9 + 1000, "clock within visit")
        require(arm not in seen.setdefault(tag, set()), "repeated arm")
        seen[tag].add(arm)
        visits.append(visit)
    require(last <= pilot.stamp(seal["finished"]), "finish")
    footer = dict(
        count=len(visits),
        settings=len(results),
        dense=sum(dense.values()),
        prefix=digest(b"".join(lines[:-1])),
        finished=seal["finished"],
    )
    require(canonical(seal) == canonical(footer), "sealed journal")
    if not practice:
        require(all(arms == set(study.ARMS) for arms in seen.values()), "four visits")
        require(set(results) == {k for k in sources if k[0] % study.SHARDS == shard}, "coverage")
    return dict(head=h, visits=visits, dense=seal["dense"], settings=seal["settings"])


def inspect(files, shard, sources=None, *, practice=False, run=RUN):
    require(run == RUN or (shard == 4 and not practice), "only the six absent targets")
    probe = hardware(files["hardware.json"], practice, run=run)
    if not practice and not probe["hardware"]["eligible"]:
        require(set(files) == {"hardware.json"}, "no measurements on unsupported CPU")
        return dict(**probe, shard=shard)
    require(set(files) == (FILES - {"native.txt"} if practice else FILES), "file set")
    tests = None if practice else pilot.native(files["native.txt"])
    batch = journal(files["journal.jsonl"], probe, shard, sources, practice=practice)
    return dict(**probe, shard=shard, tests=tests, **batch)


def folder(path):
    return {file: (path / file).read_bytes() for file in FILES if (path / file).is_file()}


def inventory():
    path = study.HERE / "records.json"
    require(sha(path) == RECORD, "archived digest")
    rows = json.loads(path.read_bytes())
    require(
        len(rows) == len(JOBS) == len(set(JOBS)) == len({r["artifact"] for r in rows}),
        "job coverage",
    )
    for i, r in enumerate(rows):
        require(r["run"] == RUN and r["revision"] == REVISION, "source run")
        require(r["job"] == JOBS[i] and r["name"] == f"complete-{i}", "matrix job")
        check_archive(r)
    return rows


def check_archive(row):
    expected = {"job", "name", "run", "revision", "artifact", "archive", "files"}
    require(set(row) == expected, "archive fields")
    require(type(row["artifact"]) is int and row["artifact"] > 0, "archive ID")
    require(study.pilot.HEX.fullmatch(row["archive"]), "archive SHA-256")
    require(set(row["files"]) in ({"hardware.json"}, FILES), "archived payloads")
    require(all(study.pilot.HEX.fullmatch(v) for v in row["files"].values()), "file digests")


def allocation(label, shard, row, answers):
    path = study.HERE / "evidence" / label
    require({p.name for p in path.iterdir()} == set(row["files"]), "published inventory")
    files = folder(path)
    require({k: digest(raw) for k, raw in files.items()} == row["files"], "published bytes")
    return inspect(files, shard, answers, run=row["run"])


def original(answers):
    machines = []
    for shard, row in enumerate(inventory()):
        machines.append(allocation(f"host{shard}", shard, row, answers))
    ready = [m for m in machines if m["hardware"]["eligible"]]
    if len(ready) == study.SHARDS:
        require(sum(len(m["visits"]) for m in ready) == 528, "528 total visits")
        require(sum(m["dense"] for m in ready) == 4 * reference.DENSE, "eligible trials")
    return machines


def read(*, git=False, grids=False, refit=False):
    if git:
        require(study.sources(REVISION) == SOURCES, "Git source inventory")
    answers, counts = reference.recover(git=git, grids=grids, refit=refit)
    return original(answers), counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--grids", action="store_true")
    cli.add_argument("--refit", action="store_true")
    cli.add_argument("--path", type=Path)
    cli.add_argument("--shard", type=int)
    cli.add_argument("--practice", action="store_true")
    args = cli.parse_args()
    params = dict(git=args.git, grids=args.grids, refit=args.refit)
    if args.path:
        if args.git:
            require(study.sources(REVISION) == SOURCES, "measured sources")
        ref = None if args.practice else reference.recover(**params)[0]
        hosts = [inspect(folder(args.path), args.shard, ref, practice=args.practice)]
    else:
        require(not args.practice and args.shard is None, "shard requires path")
        hosts, counts = read(**params)
        print(counts)
    for m in hosts:
        print(m["shard"], m["hardware"], len(m.get("visits", [])), m.get("dense"))
