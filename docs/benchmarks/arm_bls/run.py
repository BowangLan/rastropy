"""Run each paired ARM64 BLS measurement in a new interpreter in its verified environment."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.arm_bls import study
from docs.benchmarks.astropy8_cost import run as previous
from docs.benchmarks.astropy8_cost import worker
from docs.benchmarks.astropy8_cost.study import canonical, check_result, check_visit, digest, stamp
from docs.benchmarks.development275.schedule import ROOT, require


def inspect(wheel, published):
    require(__debug__ and "rastropy" not in sys.modules, "clean installer")
    worker.pinned()
    host = worker.environment()
    package = study.previous.installation()
    # Only the previous distribution has a release URL. For both
    # versions compare every installed payload to the actual archive.
    receipt = previous.release(wheel, host, package, practice=not published)
    require(worker.environment() == host, "reference modules")
    return dict(host=host, engine=package, wheel=receipt)


def invoke(py, module, *args):
    command = [str(py), "-BPs", "-m", module, *map(str, args)]
    data = subprocess.run(command, cwd=ROOT, capture_output=True)
    if data.returncode or data.stderr:
        sys.stderr.buffer.write(data.stderr)
        raise RuntimeError(f"failed child {module} ({data.returncode})")
    output = json.loads(data.stdout)
    require(canonical(output) == data.stdout, "child stdout")
    return output


def header(folder, interpreters, archives, practice):
    worker.pinned()
    host = worker.environment()
    binaries = {}
    for key in ("preview", "rust"):
        item = invoke(
            interpreters[key],
            "docs.benchmarks.arm_bls.run",
            "inspect",
            archives[key],
            *(["--published"] if key == "preview" else []),
        )
        require(item.pop("host") == host, "different reference")
        binaries[key] = item
    checks = {k: json.loads((folder / f"api{k}.json").read_bytes()) for k in ("7", "8")}
    study.gate(checks, host, practice)
    require(checks["8"]["native"] == binaries["rust"]["engine"]["native"], "candidate check")
    if not practice:
        require(binaries["preview"]["engine"]["native"] != checks["8"]["native"], "same build")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    return dict(
        host=host,
        binaries=binaries,
        checks=checks,
        revision=revision,
        plan=study.schedule(practice),
        sources={} if practice else study.inputs(),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        practice=practice,
        started=stamp(),
    )


def validate(head, index, arm, record, seen):
    use = "rust" if study.candidate(arm) else "preview"
    expected = head["binaries"][use]["engine"]
    check_visit(record, "j1637", study.WORKER[arm], head["host"], expected)
    require(record["pid"] not in seen and record["serial"] == index, "visit identity")
    seen.add(record["pid"])


def run(folder, old_python, old_wheel, new_wheel, practice):
    interpreters = dict(preview=old_python, rust=sys.executable)
    archives = dict(preview=old_wheel, rust=new_wheel)
    head = header(folder, interpreters, archives, practice)
    checksum = hashlib.sha256()
    seen = set()
    science = None
    with (folder / "journal.jsonl").open("xb") as log:

        def save(value):
            previous.event(log, checksum, value)

        save(head)
        for cycle, group in enumerate(head["plan"]):
            for position, arm in enumerate(group):
                i = cycle * len(study.ARMS) + position
                py = interpreters["rust" if study.candidate(arm) else "preview"]
                print(stamp(), i, cycle, arm, "start", flush=True)
                save(dict(start=stamp(), index=i, round=cycle, arm=arm))
                answer = invoke(
                    py,
                    previous.MODULE,
                    "j1637",
                    study.WORKER[arm],
                    folder,
                    i,
                    *(["--practice"] if practice else []),
                )
                result = answer["result"]
                record = answer["record"]
                save(dict(finish=stamp(), index=i, record=record))
                validate(head, i, arm, record, seen)
                check_result("j1637", result, practice)
                require(record["science"] == digest(result), "results fingerprint")
                if not i:
                    science = result
                    save(dict(science=science))
                require(canonical(science) == canonical(result), "changed science")
                print(stamp(), i, cycle, arm, "checked", record["cpu"], flush=True)
        require(practice or head["sources"] == study.inputs(), "source mutation")
        require(worker.environment() == head["host"], "host mutation")
        save(dict(finished=stamp(), visits=len(seen), prefix=checksum.hexdigest()))
    print("journal", checksum.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("inspect")
    audit.add_argument("wheel", type=Path)
    audit.add_argument("--published", action="store_true")
    timing = sub.add_parser("run")
    for key in ("folder", "old_python", "old_wheel", "new_wheel"):
        timing.add_argument(key, type=lambda p: Path(p).absolute())
    timing.add_argument("--practice", action="store_true")
    args = vars(cli.parse_args())
    if args.pop("command") == "inspect":
        sys.stdout.buffer.write(canonical(inspect(**args)))
    else:
        run(**args)
