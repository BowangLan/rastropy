"""Build inputs before timing, retain every visit and stop on the first failed comparison."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_survey import archive, convert
from docs.benchmarks.long_curve import worker as public
from docs.benchmarks.wise_batch import study


def prepare(folder, group, practice):
    if group == "injections":
        return study.calendar.identity(search.visits(practice))
    parents, rows = convert.source(archive.HERE)
    if practice:
        parents = parents[:32]
        rows = rows[rows["parent"] <= parents[-1]]
    return convert.build(folder.parent / "hosts.fits", parents, rows)


def run(folder, wheel, group, practice=False):
    require("rastropy" not in sys.modules and __debug__, "driver isolation")
    folder.mkdir()
    head = dict(
        group=group,
        practice=practice,
        host=host(),
        runtime=public.environment(),
        package=study.calendar.package(wheel, practice),
        plan=study.schedule(group, practice),
        sources=study.sources(),
        input=prepare(folder, group, practice),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        started=public.stamp(),
    )
    study.check_head(head)
    seal = hashlib.sha256()
    seen, reference = set(), {}
    with (folder / "journal.jsonl").open("xb") as journal:

        def save(item):
            raw = canonical(item) + b"\n"
            journal.write(raw)
            journal.flush()
            os.fsync(journal.fileno())
            seal.update(raw)

        save(head)
        for i, (mark, arm) in enumerate(head["plan"]):
            command = [
                sys.executable,
                "-BPs",
                "-m",
                "docs.benchmarks.wise_batch.worker",
                str(folder),
                str(wheel),
                group,
                arm,
                str(mark),
            ]
            if practice:
                command.append("--practice")
            save(dict(index=i, round=mark, arm=arm, started=public.stamp()))
            child = subprocess.run(command, cwd=ROOT, capture_output=True)
            if child.returncode or child.stderr:
                sys.stderr.buffer.write(child.stderr)
                raise RuntimeError(f"worker {i} failed ({child.returncode})")
            item = json.loads(child.stdout)
            require(canonical(item) + b"\n" == child.stdout, "worker encoding")
            save(dict(index=i, completed=public.stamp(), record=item))
            study.validate(head, item, i, seen, reference)
            print(group, i, mark, arm, item.get("timings", item["result"]["fits"]), flush=True)
        require(study.sources() == head["sources"] and host() == head["host"], "same study")
        require(study.calendar.package(wheel, practice) == head["package"], "same wheel")
        save(dict(count=len(seen), prefix=seal.hexdigest(), finished=public.stamp()))
    print("WISE_BATCH_JOURNAL_SHA256", seal.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=lambda p: Path(p).resolve())
    cli.add_argument("wheel", type=lambda p: Path(p).resolve())
    cli.add_argument("group", choices=study.GROUPS)
    cli.add_argument("--practice", action="store_true", help="untimed subset")
    run(**vars(cli.parse_args()))
