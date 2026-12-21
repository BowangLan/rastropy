"""Launch a fixed visit schedule, preserving every launch, result, and partial journal."""

import argparse
import json
import lzma
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from docs.benchmarks.bls_wide import study
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest


def stamp():
    return datetime.now(timezone.utc).isoformat()


def child(folder, mark, arm, practice):
    variant = study.variant(arm)
    site = folder / variant / "site"
    paths = [ROOT] if variant == "stock" else [site, ROOT]
    command = [
        sys.executable,
        "-BPs",
        str(study.HERE / "worker.py"),
        arm,
        str(mark),
        str(site),
        json.dumps(practice),
    ]
    raw = subprocess.check_output(
        command, cwd=folder, env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
    )
    doc = json.loads(raw)
    require(canonical(doc) + b"\n" == raw, "worker serialization")
    return doc


def run(folder, practice=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    probe = study.public_status()
    require(
        (raw / "hardware.json").read_bytes() == canonical(probe) + b"\n", "initial hardware check"
    )
    binaries = {name: wheel(folder / name) for name in ("avx2", "wide")}
    h = dict(
        **probe,
        practice=practice,
        host=host(),
        plan=study.sequence(practice),
        binaries=binaries,
        sources=study.sources(),
        started=stamp(),
    )
    study.check_head(h)
    path = raw / "journal.jsonl"
    seen, ref, dense = set(), None, None
    with path.open("xb") as journal:

        def append(row):
            journal.write(canonical(row) + b"\n")
            journal.flush()

        append(h)
        for i, (mark, arm) in enumerate(h["plan"]):
            launch = dict(i=i, mark=mark, arm=arm, started=stamp())
            append(launch)
            print(i, mark, arm, "starting", flush=True)
            doc = child(folder, mark, arm, practice)
            visit = doc["visit"]
            append(dict(i=i, visit=visit, completed=stamp()))
            payload = canonical(doc["cases"])
            observed = digest(payload)
            if observed != ref:
                with (raw / f"cases{i:02d}.json.xz").open("xb") as out:
                    out.write(lzma.compress(payload, preset=3))
            if i == 0:
                ref = observed
                dense = study.validate(doc["cases"], practice)
            require(observed == ref == visit["outcome"], "Astropy reference")
            study.check_visit(h, visit, i, seen, ref, dense)
            print(i, mark, arm, visit["wide"], visit["timings"], "matched", flush=True)
        require(host() == h["host"] and study.public_status() == probe, "same host")
        require(study.sources() == h["sources"], "unchanged files")
        require(all(wheel(folder / k) == v for k, v in binaries.items()), "installations unchanged")
        append(
            dict(count=len(seen), prefix=sha(path), reference=ref, dense=dense, finished=stamp())
        )
    print("WIDE_JOURNAL_SHA256", sha(path), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--practice", action="store_true")
    args = cli.parse_args()
    run(args.folder.resolve(), args.practice)
