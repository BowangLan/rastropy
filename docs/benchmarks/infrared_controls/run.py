"""Build one input, check all three searches, then time only the unaltered matched sample."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_controls import sample, study
from docs.benchmarks.infrared_survey import check, convert
from docs.benchmarks.long_curve import worker as public

MODULE = "docs.benchmarks.infrared_controls.worker"


def prepare(folder, wheel, practice):
    require("rastropy" not in sys.modules, "clean driver")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        files = study.inputs(practice)
        source = folder / "observations.fits"
        if not practice:
            convert.build(source, *sample.source())
        expected = check.initial(source)
        n = len(expected["parents"]) // 2
        require(n and len(expected["parents"]) == 2 * n, "matching")
        record = dict(
            host=host(),
            runtime=public.environment(),
            package=public.release(wheel),
            input=digest(canonical(expected)),
            samples=expected["visits"],
            fits=expected["fits"],
            field_fits=2 * sum(k >= 2 for k in expected["lengths"][n:]),
            sources=files,
            pairs=n,
            practice=practice,
            schedule=study.schedule(practice),
            started=public.stamp(),
        )
        study.check_header(record)
    with (folder / "inputs.json").open("xb") as f:
        f.write(canonical(expected))
    return record


def run(folder, wheel, practice=False):
    if not practice:
        folder.mkdir()
    head = prepare(folder, wheel, practice)
    accumulator = hashlib.sha256()
    checks, seen = {}, set()
    with (folder / "journal.jsonl").open("xb") as file:

        def save(event):
            raw = canonical(event) + b"\n"
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
            accumulator.update(raw)

        save(head)
        for index, (round_id, arm) in enumerate(head["schedule"]):
            cmd = [sys.executable, "-BPs", "-m", MODULE, str(folder), str(wheel), arm]
            if round_id == -1:
                cmd.append("--audit")
            start = public.stamp()
            save(dict(index=index, round=round_id, arm=arm, start=start))
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            if result.returncode or result.stderr:
                sys.stderr.buffer.write(result.stderr)
                raise RuntimeError(f"worker failed {index} {arm} ({result.returncode})")
            item = json.loads(result.stdout)
            require(canonical(item) + b"\n" == result.stdout, "standard output")
            save(dict(index=index, finish=public.stamp(), item=item))
            study.validate(head, checks, round_id, arm, item, seen)
            print(index, round_id, arm, "checked", flush=True)
        require(head["sources"] == study.inputs(practice), "changed files")
        require(
            digest(canonical(check.initial(folder / "observations.fits"))) == head["input"],
            "changed source",
        )
        for arm in ("stock", "rust"):
            require(sha(folder / arm / "replay.json.xz") == checks["archive"], "replay")
            for key, data in checks["results"].items():
                require(sha(folder / arm / (key + ".csv")) == data["file"], "output")
        save(dict(completed=public.stamp(), visits=len(seen), prefix=accumulator.hexdigest()))
    print("journal", accumulator.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=lambda p: Path(p).resolve())
    cli.add_argument("wheel", type=lambda p: Path(p).resolve())
    cli.add_argument(
        "--practice", action="store_true", help="one unscored round on a supplied fixture"
    )
    run(**vars(cli.parse_args()))
