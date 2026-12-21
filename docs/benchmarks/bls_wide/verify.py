"""Verify every hardware allocation, Astropy comparison and clock in the AVX-512 trial."""

import argparse
import json
import lzma
import re
from datetime import datetime, timedelta
from pathlib import Path

from docs.benchmarks.bls_wide import study, worker
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection.verify import BUILD
from docs.benchmarks.record_checks import paired

REVISION = "41f473ae8e91ceed06f06e6c86aaf0e9ec6d117a"
RUN = 50798040691
JOBS = (156764789376, 156764788940, 156764789407)
SOURCES = dict(count=373, digest="cdaaa94d437313dd32f474f79609284b0ff5acafac54c08b5649014ff88063c2")
RECORD = "20621100f669e5c6bf9bb18e3cc29ab1133747842971ebd94660f4278dd4afb8"
SEED = 3802026
METRICS = ("all", *study.SETTINGS)
FILES = {"hardware.json", "cases00.json.xz", "journal.jsonl", "native.txt"}


def stamp(value):
    time = datetime.fromisoformat(value)
    require(time.utcoffset() == timedelta(), "UTC timestamp")
    return time


def hardware(raw, practice=False):
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "hardware encoding")
    require(set(doc) == {"run", "attempt", "hardware"}, "allocation record")
    if not practice:
        require(doc["run"] == str(RUN) and doc["attempt"] == "1", "registered job")
    machine = doc["hardware"]
    require(set(machine) == {"cpus", "models", "eligible", "flags"}, "CPU record")
    flags, models = machine["flags"], machine["models"]
    require(flags == sorted(set(flags) & study.FEATURES), "feature inventory")
    require(machine["eligible"] is (set(flags) == study.FEATURES), "eligibility")
    require(models and sorted(set(models)) == models and all(models), "machine name")
    require(type(machine["cpus"]) is int and machine["cpus"] >= 1, "logical CPUs")
    return doc


def native(raw):
    text = raw.decode()
    for name in (
        "exact_bins_at_ulp_neighbors_cycles_and_all_tails",
        "every_start_in_full_masks_and_overlapping_tails",
        "period_order_collisions_and_worker_boundaries",
    ):
        require(text.count(f"test bls::unit::wide::tests::{name} ... ok\n") == 1, "wide test")
    found = re.findall(r"test result: ok\. (\d+) passed; 0 failed; 0 ignored;", text)
    require(len(found) == 1 and int(found[0]) == text.count(" ... ok\n"), "native tests")
    return int(found[0])


def reference(raw, practice=False, refit=False):
    data = lzma.decompress(raw)
    cases = json.loads(data)
    require(data == canonical(cases), "case encoding")
    dense = study.validate(cases, practice)
    if not practice:
        require(dense == 2_156_728, "eligible period count")
    if refit:
        require(digest(canonical(worker.reference())) == study.scores.STACK, "reference stack")
        trials = list(study.inputs(practice))
        for key in study.SETTINGS:
            fits = [worker.search(row, key, None, None) for row in trials]
            require(canonical(fits) == canonical(cases[key]), f"Astropy replay {key}")
    return digest(data), dense


def journal(raw, probe, ref, dense, practice=False):
    plan = study.sequence(practice)
    lines = raw.splitlines(keepends=True)
    require(len(lines) == 2 * len(plan) + 2, "complete journal")
    h, *events, seal = map(json.loads, lines)
    require(raw == b"".join(canonical(e) + b"\n" for e in [h, *events, seal]), "journal encoding")
    require(h["practice"] is practice and probe.items() <= h.items(), "hardware and mode")
    study.check_head(h)
    if not practice:
        require(h["sources"] == SOURCES and h["host"]["revision"] == REVISION, "measured code")
    expected = dict(
        count=len(plan), prefix=digest(b"".join(lines[:-1])), reference=ref, dense=dense
    )
    require(canonical(seal) == canonical(dict(**expected, finished=seal["finished"])), "seal")
    last, seen, visits, builds = stamp(h["started"]), set(), [], {}
    for i, (mark, arm) in enumerate(plan):
        launch, end = events[i * 2 : i * 2 + 2]
        require(set(launch) == {"i", "mark", "arm", "started"}, "launch fields")
        require(set(end) == {"i", "visit", "completed"}, "completion fields")
        require(
            (launch["i"], end["i"], launch["mark"], launch["arm"]) == (i, i, mark, arm), "order"
        )
        start, done = stamp(launch["started"]), stamp(end["completed"])
        require(last <= start < done, "nonoverlap")
        last = done
        r = end["visit"]
        study.check_visit(h, r, i, seen, ref, dense)
        if arm != "stock":
            build = dict(r["build"])
            require(build.pop("jackknife_variance_lanes") in (4, 8), "native lanes")
            require(digest(canonical(build)) == BUILD, "release settings")
            require(builds.setdefault("common", r["build"]) == r["build"], "stable builds")
        total = sum(row["wall"] for row in r["timings"].values())
        require(total <= (done - start).total_seconds() * 1e9 + 1000, "time within worker")
        visits.append(r)
    require(last <= stamp(seal["finished"]), "finish")
    return h, visits


def estimates(visits):
    """Sum within a worker before taking paired medians. Only score rounds 1 to 8."""
    rounds = [{} for _ in range(8)]
    require(
        [(r["round"], r["arm"]) for r in visits] == list(map(tuple, study.sequence(False))),
        "complete schedule",
    )
    for r in visits:
        if r["round"] < 1:
            continue
        current = rounds[r["round"] - 1]
        current[r["arm"]] = r["timings"]
    require(all(set(group) == set(study.ARMS) for group in rounds), "all arms")
    results = {}
    for key in METRICS:
        keys = study.SETTINGS if key == "all" else [key]
        data = [
            {
                arm: {k: sum(times[name][k] for name in keys) for k in ("cpu", "wall")}
                for arm, times in group.items()
            }
            for group in rounds
        ]
        results[key] = {k: paired(data, SEED, study.ARMS, k) for k in ("cpu", "wall")}
    return results


def qualify(machines):
    """The prespecified advancement rule uses CPU time on every eligible host."""
    require(len(machines) == len(JOBS), "all allocations")
    gains = 0
    for machine in machines:
        if machine["hardware"]["eligible"]:
            results = machine["estimates"]
            if any(results[k]["cpu"]["decision"] == "Slower" for k in METRICS):
                return False
            gains += results["all"]["cpu"]["decision"] == "Faster"
        else:
            require("estimates" not in machine, "unavailable hardware")
    return gains > 0


def inspect(files, *, practice=False, refit=False):
    probe = hardware(files["hardware.json"], practice)
    if not practice and not probe["hardware"]["eligible"]:
        require(set(files) == {"hardware.json"}, "no timing on unsupported CPU")
        return probe
    require(set(files) == (FILES - {"native.txt"} if practice else FILES), "file coverage")
    tests = None if practice else native(files["native.txt"])
    ref, dense = reference(files["cases00.json.xz"], practice, refit)
    head, visits = journal(files["journal.jsonl"], probe, ref, dense, practice)
    doc = dict(**probe, tests=tests, reference=ref, dense=dense, header=head, visits=visits)
    if not practice:
        doc["estimates"] = estimates(visits)
    return doc


def inventory():
    path = study.HERE / "records.json"
    require(sha(path) == RECORD, "host inventory")
    records = json.loads(path.read_bytes())
    require(len(records) == len(JOBS) == len({row["artifact"] for row in records}), "allocations")
    for i, row in enumerate(records):
        require(row["revision"] == REVISION and row["run"] == RUN, "publication run")
        require(row["job"] == JOBS[i] and row["name"] == f"wide-{i}", "matrix job")
        require(study.HEX.fullmatch(row["archive"]) and set(row["files"]) <= FILES, "archive")
    return records


def read(git=False, refit=False):
    if git:
        require(study.sources(REVISION) == SOURCES, "Git source files")
    machines, references = [], set()
    for i, row in enumerate(inventory()):
        files = {}
        for name, expected in row["files"].items():
            path = study.HERE / "evidence" / f"host{i}" / name
            files[name] = path.read_bytes()
            require(digest(files[name]) == expected, "published bytes")
        machine = inspect(files, refit=refit and not references)
        if "reference" in machine:
            references.add(machine["reference"])
        machines.append(machine)
    require(len(references) <= 1, "same Astropy results across machines")
    return machines


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--refit", action="store_true")
    cli.add_argument("--practice", type=Path, help="records directory of a local untimed rehearsal")
    args = cli.parse_args()
    if args.practice:
        files = {p.name: p.read_bytes() for p in args.practice.iterdir()}
        checked = inspect(files, practice=True, refit=args.refit)
        print(checked["hardware"], checked["reference"])
    else:
        machines = read(args.git, args.refit)
        for i, m in enumerate(machines):
            print(i, m["hardware"], m.get("tests"), m.get("reference"))
            for k, v in m.get("estimates", {}).items():
                print(" ", k, v["cpu"]["decision"], v["cpu"]["ratio"])
        print("Advance to complete grids", qualify(machines))
