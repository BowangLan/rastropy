"""Record public-wheel comparisons in append-only journals, keeping every completed visit."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import warnings
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from docs.benchmarks.astropy8_cost import study, worker
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.infrared_survey import archive, check, convert

MODULE = "docs.benchmarks.astropy8_cost.worker"


def release(path, host, engine, practice):
    abi = "cp312-cp312"
    require(
        path.name.startswith(f"rastropy-{study.EDITION}-{abi}-") and path.suffix == ".whl",
        "wheel name",
    )
    pkg = distribution("rastropy")
    key = host["machine"], sys.platform, "3.12"
    if not practice:
        metadata = json.loads((study.RELEASE / "builds.json").read_bytes())
        require(metadata["tag"] == study.TAG, "release name")
        (item,) = [v for v in metadata["wheels"] if (v["machine"], v["system"], v["python"]) == key]
        require(item["name"] == path.name and item["sha"] == sha(path), "release wheel")
        url = json.loads(pkg.read_text("direct_url.json"))["url"]
        require(unquote(url) == unquote(item["url"].split("#")[0]), "download URL")
    with ZipFile(path) as wheel:
        names = wheel.namelist()
        require(len(names) == len(set(names)), "duplicate wheel member")
        entries = [n for n in names if not n.endswith(".dist-info/RECORD")]
        require(len(entries) == 18, "wheel files")
        for name in entries:
            target = Path(pkg.locate_file(name)).resolve()
            require(target.is_relative_to(Path(sys.prefix).resolve()), "wheel path")
            raw = wheel.read(name)
            require(target.read_bytes() == raw, "installed file")
            if name.startswith("rastropy/_native."):
                require(engine["native"] == hashlib.sha256(raw).hexdigest(), "extension identity")
    return dict(name=path.name, sha=sha(path), installed=len(entries))


def visit(arm, job, folder, serial, practice):
    cmd = [sys.executable, "-BPs", "-m", MODULE, job, arm, str(folder), str(serial)]
    if practice:
        cmd.append("--practice")
    data = subprocess.check_output(cmd, cwd=folder)
    response = json.loads(data)
    require(data == study.canonical(response), "ordinary stdout")
    return response


def event(log, hasher, entry):
    line = study.canonical(entry)
    log.write(line)
    log.flush()
    os.fsync(log.fileno())
    hasher.update(line)


def run(job, folder, wheel, practice=False):
    require(__debug__ and "rastropy" not in sys.modules, "driver startup")
    worker.pinned()
    host = worker.environment()
    engine = study.installation()
    release_info = release(wheel, host, engine, practice)
    require(worker.environment() == host, "unmodified stack")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip()
    plan = study.plan(practice)
    sources = {} if practice else study.manifest()
    run_id = os.environ.get("GITHUB_RUN_ID")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    folder.mkdir()
    head = dict(
        job=job,
        revision=revision,
        sources=sources,
        practice=practice,
        plan=plan,
        host=host,
        wheel=release_info,
        engine=engine,
        started=study.stamp(),
        run=run_id,
        attempt=attempt,
    )
    hasher = hashlib.sha256()
    pids = set()
    science = None
    with (folder / "journal.jsonl").open("xb") as log:
        event(log, hasher, head)
        if job == "infrared":
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                path = folder / "measurements.fits"
                convert.build(path, *convert.source(archive.HERE))
                inputs = check.initial(path)
                (folder / "inputs.json").write_bytes(study.canonical(inputs))
        for index, sequence in enumerate(plan):
            for offset, arm in enumerate(sequence):
                serial = 4 * index + offset
                print(study.stamp(), job, index, arm, "start", flush=True)
                response = visit(arm, job, folder, serial, practice)
                r = response["record"]
                result = response["result"]
                study.check_visit(r, job, arm, host, engine)
                study.check_result(job, result, practice)
                require(r["pid"] not in pids and r["serial"] == serial, "worker identity")
                require(study.digest(result) == r["science"], "output fingerprint")
                pids.add(r["pid"])
                if not serial:
                    science = result
                    event(log, hasher, dict(science=science))
                require(study.canonical(result) == study.canonical(science), "science changed")
                if job == "infrared":
                    require(inputs["file"] == result["inputs"]["file"], "FITS identity")
                    require(
                        (folder / f"output{serial:02d}.csv").read_bytes()
                        == (folder / "output00.csv").read_bytes(),
                        "CSV bytes",
                    )
                event(log, hasher, r)
                print(study.stamp(), job, index, arm, "matched", study.digest(r), flush=True)
        require(practice or study.manifest() == sources, "source change")
        require(worker.environment() == host and engine == study.installation(), "runtime change")
        event(
            log, hasher, dict(completed=study.stamp(), prefix=hasher.hexdigest(), visits=len(pids))
        )
    print(job, "journal", hasher.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("job", choices=study.SCENARIOS)
    cli.add_argument("folder", type=lambda p: Path(p).resolve())
    cli.add_argument("wheel", type=lambda p: Path(p).resolve())
    cli.add_argument("--practice", action="store_true", help="small grid, one unscored round")
    run(**vars(cli.parse_args()))
