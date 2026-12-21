"""Audit the recorded pairs, including the interrupted job and its separate completion."""

import argparse
import json
import subprocess
from typing import NamedTuple

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import audit, signals, study
from docs.benchmarks.eclipse_selection.completion import bridge, prefix, ties
from docs.benchmarks.eclipse_selection.sample import HERE, K
from docs.benchmarks.period_checks import check_window
from docs.benchmarks.record_checks import git_sources

RUN = 50666811563
REGISTER = "0f1d61ddc039e8ce49eaea98b77e6a11191b194f05f08cc63bf5777e96226442"
INTERRUPTED = "8feee95f9c462c5a3b6aa4aed54ce2bce09528a4ad87ca6c082ece33600e59be"
ABORTED = "9e0455fd431d9a61c18b3a7ce7b4a31cc705178b829fc5ffac2d878ff04af123"
STACK = "0a3facdb48fd488e5f7eb3a666278ec3438d7774c2915e86e760ed52cf83dbcd"
BUILD = "d19fe778eb36f9a11d1564356e30436c758de4807a5620a8e7d2f25b1c9e6e1d"
NATIVE = "488d8ef6a4ef859ae060f8c24cb6b0e1346104933b5c32e7161ea93ddee44895"
WHEEL = "6357f694c29d8cc3fcda38a7e2792ab41ba89a34a0065a330243d590b06533c4"
REBUILT = "010e256d5051cf6fc5a49011272e783f2971348a1a3cb00d8bef5fe6ad57ba0a"
README = "c24645ec828b282cb6068b2328f438a3e09969ed79b3481f0bb18d5175f11fb0"


class Pair(NamedTuple):
    index: int
    case: str
    job: int
    model: str
    supplemental: bool
    block: dict


def check_git(revisions):
    names = (HERE / "sources.txt").read_text().splitlines()
    files = git_sources(bridge.ORIGINAL, study.FILES, names)
    require(dict(files=len(files), combined=digest(canonical(files))) == bridge.SOURCE, "plan")
    for name in study.FILES:
        if name.startswith(("benchmarks/", "docs/", "examples/")):
            require(sha(ROOT / name) == files[name], name)
    readme = subprocess.check_output(["git", "show", bridge.ORIGINAL + ":README.md"], cwd=ROOT)
    require(digest(readme) == README, "wheel metadata")
    for revision in revisions:
        tree = subprocess.check_output(
            ["git", "ls-tree", "--name-only", "-r", revision, "rust/src", "src/rastropy"],
            cwd=ROOT,
            text=True,
        )
        paths = [p for p in tree.splitlines() if p.endswith((".py", ".rs"))]
        extra = git_sources(revision, bridge.FILES, paths)
        for name in bridge.FILES:
            require(sha(ROOT / name) == extra[name], name)


def archive(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, path.name)
    doc = json.loads(raw)
    require(canonical(doc) + b"\n" == raw, "record encoding")
    return doc


def registry():
    require(sha(HERE / "records.json") == REGISTER, "record index")
    require(sha(bridge.HERE / "interrupted.json") == INTERRUPTED, "interruptions")
    info = json.loads((HERE / "records.json").read_bytes())
    require(info["revision"] == bridge.ORIGINAL and info["run"] == RUN, "original run")
    attempt = archive(bridge.HERE / "attempt-446b377.jsonl", ABORTED)
    require(attempt["run"] == "50686096607" and not attempt["complete"], "recorder failure")
    require(attempt["index"] == 19 and not attempt["pairs"], "empty first attempt")
    return info


def runtime(doc, revision, run, supplemental):
    require(doc["run"] == str(run) and doc["attempt"] == "1", "job")
    require(doc["artificial"] is False, "catalog sample")
    machine = doc["host"]
    require(machine["revision"] == revision and machine["environment"] == ENV, "source or env")
    require(machine["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "plan")
    require(len(machine["cpus"]) == 1 and machine["python"] == "3.12.16", "one CPU")
    system = machine["platform"]
    require(system.startswith("Linux-") and "x86_64" in system and machine["model"], "machine")
    wheel = REBUILT if supplemental else WHEEL
    require(doc["binaries"] == {"native": NATIVE, "wheel": wheel}, "release artifacts")
    if supplemental:
        require(doc["sources"]["readme"] == README, "original metadata")
    else:
        require(doc["sources"] == bridge.SOURCE, "original code and data")
    # A journal can be empty or contain just a lone stock visit if a worker stopped.
    if doc["pairs"]:
        require(digest(canonical(doc["stack"])) == STACK, "reference libraries")
        build = doc["build"].copy()
        require(build.pop("jackknife_variance_lanes") in (4, 8), "CPU feature selection")
        require(digest(canonical(build)) == BUILD, "build flags")


def include(pairs, doc, job, supplemental=False):
    for block in doc["pairs"]:
        inputs = block["science"]["inputs"]
        key = inputs["index"], inputs["case"]
        require(key not in pairs, "repeated pair")
        pairs[key] = Pair(*key, job, doc["host"]["model"], supplemental, block)


def assemble(info, *, refit=False, partial=False):
    """Require one original prefix plus only its missing suffix for each failed group."""
    pairs = {}
    unpaired = []
    jobs = set()
    failed = prefix.REGISTER
    groups = info["cohorts"]
    require(not (groups.keys() & failed.keys()), "overlapping cohorts")
    keys = {f"{i:02d}" for i in range(study.SHARDS)}
    supplied = groups.keys() | failed.keys()
    require(supplied <= keys and (partial or supplied == keys), "missing cohorts")
    for code in sorted(supplied):
        i = int(code)
        if code in failed:
            job = failed[code]["job"]
            doc, lone = prefix.read(i)
            unpaired.extend(lone)
        else:
            job = groups[code]["job"]
            doc = archive(HERE / f"cohort{code}.json", groups[code]["sha"])
            study.verify(doc, i)
        runtime(doc, bridge.ORIGINAL, RUN, False)
        require(job not in jobs, "repeated job")
        jobs.add(job)
        include(pairs, doc, job)
    for code, entry in info["supplement"].items():
        index, start, job = int(code), entry["start"], entry["job"]
        require(f"{index // study.GROUP:02d}" in failed, "replacing a successful cohort")
        require(job not in jobs, "repeated job")
        jobs.add(job)
        doc = archive(HERE / f"finish{code}.json", entry["sha"])
        runtime(doc, entry["rev"], entry["run"], True)
        bridge.verify(doc, index, start, refit)
        require([digest(canonical(b)) for b in doc["pairs"]] == entry["matched"], "pair log")
        include(pairs, doc, job, True)
    expected = [(i, c) for i in range(K) for c in signals.CASES]
    require(pairs.keys() <= set(expected) and (partial or len(pairs) == len(expected)), "schedule")
    return [pairs[key] for key in expected if key in pairs], unpaired


def check_pairs(pairs, *, grids=False, partial=False):
    curves = signals.load()
    count = {
        "eligible": 0,
        "native": 0,
        "delegated": 0,
        "native_periods": 0,
        "delegated_periods": 0,
        "no_fit": 0,
        "supplementary": 0,
    }
    for index, case, _, _, additional, pair in pairs:
        science = pair["science"]
        meta = science["inputs"]
        require(index == meta["index"] and case == meta["case"], "pair identity")
        count["supplementary"] += int(additional)
        series = signals.prepare(
            curves[meta["name"]], index, case, signals.assign(index, curves[meta["name"]])
        )
        count["eligible"] += int(series.info["eligible"])
        for key, result in ties.first_view(science["bands"]).items():
            check_window(key, series.time, series.flux, result, full=grids)
            missing = result.get("no_fit", [])
            route = "delegated" if missing else "native"
            count[route] += 1
            count[route + "_periods"] += result["sizes"][1]
            count["no_fit"] += len(missing)
    if not partial:
        require(count["eligible"] == 383, "eligible curves")
        require(count["native"] + count["delegated"] == 766, "band searches")
        require(
            count["native_periods"] + count["delegated_periods"] == 4_731_207_631, "grid totals"
        )
    return count


def read(*, git=False, grids=False, refit=False, partial=False):
    info = registry()
    if git:
        check_git({e["rev"] for e in info["supplement"].values()})
    audit.inspect(HERE)
    pairs, lone = assemble(info, refit=refit, partial=partial)
    counts = check_pairs(pairs, grids=grids, partial=partial)
    return pairs, dict(pairs=len(pairs), unpaired=len(lone), **counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="rebuild source manifests from Git")
    cli.add_argument("--grids", action="store_true", help="reconstruct grids and input states")
    cli.add_argument("--refit", action="store_true", help="also refit compressed ties and no-fits")
    cli.add_argument("--partial", action="store_true", help="audit available records only")
    args = cli.parse_args()
    result = read(**vars(args))[1]
    print("Partial audit" if args.partial else "Full sample", result)
