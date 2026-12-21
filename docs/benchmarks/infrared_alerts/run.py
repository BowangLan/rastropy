"""Journal every worker of the single-visit study, including an unfinished launch."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import search, study
from docs.benchmarks.long_curve import worker as public

MODULE = "docs.benchmarks.infrared_alerts.worker"


def run(folder, wheel, practice=False):
    require("rastropy" not in sys.modules and __debug__, "clean driver")
    folder.mkdir()
    head = dict(
        host=host(),
        runtime=public.environment(),
        package=study.calendar.package(wheel, practice),
        sources=study.sources(practice),
        input=study.calendar.identity(search.visits(practice)),
        schedule=[list(s) for s in study.prior.schedule(practice)],
        practice=practice,
        started=public.stamp(),
    )
    study.calendar.check_header(head)
    acc = hashlib.sha256()
    reference, seen = {}, set()
    with (folder / "journal.jsonl").open("xb") as file:

        def save(event):
            raw = canonical(event) + b"\n"
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
            acc.update(raw)

        save(head)
        for i, (mark, arm) in enumerate(head["schedule"]):
            cmd = [sys.executable, "-BPs", "-m", MODULE, str(folder), str(wheel), arm]
            if mark == -1:
                cmd.append("--examine")
            if practice:
                cmd.append("--practice")
            save(dict(index=i, round=mark, arm=arm, start=public.stamp()))
            child = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            if child.returncode or child.stderr:
                sys.stderr.buffer.write(child.stderr)
                raise RuntimeError(f"worker {i} failed on {arm} ({child.returncode})")
            item = json.loads(child.stdout)
            study.validate(head, item, mark, arm, seen, reference)
            save(dict(index=i, completed=public.stamp(), record=item))
            print(i, mark, arm, item.get("timings", item["result"]["fits"]), flush=True)
        require(
            head["sources"] == study.sources(practice) and host() == head["host"], "changed study"
        )
        save(dict(prefix=acc.hexdigest(), count=len(seen), finished=public.stamp()))
    print("ALERTS_SHA256", acc.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=lambda p: Path(p).resolve())
    cli.add_argument("wheel", type=lambda p: Path(p).resolve())
    cli.add_argument("--practice", action="store_true", help="one unscored round on a subset")
    run(**vars(cli.parse_args()))
