"""Run one balanced shard. Check newer Rust against the older path on every visit."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.bls_complete import study
from docs.benchmarks.bls_wide.run import stamp
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest


def child(folder, index, setting, arm, practice):
    mode = study.pilot.variant(arm)
    site = folder / mode / "site"
    paths = [ROOT] if mode == "stock" else [site, ROOT]
    command = [
        sys.executable,
        "-BPs",
        str(study.HERE / "worker.py"),
        str(index),
        setting,
        arm,
        str(site),
        json.dumps(practice),
    ]
    raw = subprocess.check_output(
        command, cwd=folder, env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
    )
    doc = json.loads(raw)
    require(canonical(doc) + b"\n" == raw, "worker serialization")
    return doc


def run(folder, shard, practice=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    out = folder / "records"
    probe = study.pilot.public_status()
    require((out / "hardware.json").read_bytes() == canonical(probe) + b"\n", "hardware")
    bins = {k: wheel(folder / k) for k in ("avx2", "wide")}
    head = dict(
        **probe,
        shard=shard,
        practice=practice,
        plan=study.schedule(shard, practice),
        host=host(),
        binaries=bins,
        sources=study.sources(),
        started=stamp(),
    )
    study.check_head(head)
    seen, reference, dense = set(), {}, {}
    name = out / "journal.jsonl"
    with name.open("xb") as stream:

        def save(r):
            stream.write(canonical(r) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())

        save(head)
        for i, (index, setting, arm) in enumerate(head["plan"]):
            print(i, index, setting, arm, "starting", flush=True)
            save(dict(index=i, star=index, setting=setting, arm=arm, started=stamp()))
            result = child(folder, index, setting, arm, practice)
            row, science = result["visit"], result["science"]
            fp = digest(canonical(science))
            end = dict(index=i, visit=row, completed=stamp())
            first = (index, setting) not in reference
            if first or fp != reference[index, setting]:
                end["science"] = science
            save(end)
            if first:
                study.check_science(science, index, setting, practice)
                reference[index, setting] = fp
                dense[index, setting] = sum(x[1] for x in science["counts"].values())
            require(fp == reference[index, setting], "variant mismatches reference")
            study.validate(head, row, i, seen, fp, dense[index, setting])
            print(i, index, setting, arm, row["wide"], "matched", flush=True)
        require(host() == head["host"] and study.pilot.public_status() == probe, "same hardware")
        require(study.sources() == head["sources"], "unchanged source")
        require(all(wheel(folder / k) == v for k, v in bins.items()), "same installations")
        save(
            dict(
                count=len(seen),
                settings=len(reference),
                dense=sum(dense.values()),
                prefix=sha(name),
                finished=stamp(),
            )
        )
    print("COMPLETE_JOURNAL_SHA256", sha(name), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=lambda p: Path(p).resolve())
    cli.add_argument("shard", type=int)
    cli.add_argument("--practice", action="store_true")
    run(**vars(cli.parse_args()))
