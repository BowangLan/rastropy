"""One pass over a fixed set of systems. Measure whole validation cost only."""

import argparse
import importlib.metadata
import os
import resource
import sys
import time
import warnings
from pathlib import Path
from zipfile import ZipFile

from astropy.utils import data

import rastropy as rt
from docs.benchmarks.bls_wide.run import stamp
from docs.benchmarks.bls_wide.worker import reference
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.half_orbit import study
from docs.benchmarks.keller_sample.worker import bindings
from rastropy import _native


def installation(wheel):
    require(sha(wheel) == study.WHEEL, "pinned release wheel")
    dist = importlib.metadata.distribution("rastropy")
    root = Path(sys.prefix).resolve()
    require(Path(rt.__file__).resolve().is_relative_to(root), "installed package")
    require(Path(_native.__file__).resolve().is_relative_to(root), "installed native extension")
    with ZipFile(wheel) as package:
        files = [n for n in package.namelist() if not n.endswith(".dist-info/RECORD")]
        require(len(set(files)) == len(files) == 179, "wheel payload inventory")
        for name in files:
            path = Path(dist.locate_file(name)).resolve()
            require(path.is_relative_to(root) and path.read_bytes() == package.read(name), name)
    native = sha(Path(_native.__file__))
    require(native == study.NATIVE, "extension identity")
    stack = reference()
    require(digest(canonical(stack)) == study.snr.STACK, "reference stack")
    return dict(wheel=study.WHEEL, native=native, files=len(files), reference=stack)


def sources():
    """Record the executed Python sources and the plan and environment definition."""
    files = {
        "uv.lock",
        "pyproject.toml",
        ".github/workflows/short-eclipses.yml",
        "docs/benchmarks/half_orbit/METHOD.md",
        "docs/benchmarks/half_orbit/PROOF.md",
        "docs/benchmarks/half_orbit/measure.sh",
        "docs/benchmarks/half_orbit/run.py",
    }
    for name, module in list(sys.modules.items()):
        if name.split(".", 1)[0] not in ("docs", "benchmarks", "examples"):
            continue
        path = getattr(module, "__file__", None)
        if path is not None:
            files.add(Path(path).resolve().relative_to(ROOT).as_posix())
    return {k: sha(ROOT / k) for k in sorted(files)}


def run(output, group, shard, wheel, *, practice=False):
    require(__debug__ and "RASTROPY_DISABLE_ACCELERATION" not in os.environ, "normal execution")
    data.conf.allow_internet = False
    environment = installation(wheel)
    plan = study.sequence(group, shard, practice)
    machine = host()
    saved = bindings()
    head = dict(
        group=group,
        shard=shard,
        practice=practice,
        plan=plan,
        started=stamp(),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        stack=environment,
        host=machine,
        sources=sources(),
    )
    with output.open("xb") as f:

        def append(row):
            raw = canonical(row) + b"\n"
            f.write(raw)
            f.flush()

        append(head)
        prior = {} if practice else study.references(group)
        fields = study.signals.load() if group == "field" and not practice else None
        for i, (index, case, key) in enumerate(plan):
            item = dict(position=i, index=index, case=case, setting=key, started=stamp())
            append(item)
            t0 = time.process_time_ns()
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                series, meta = study.inputs(index, case, practice, fields)
                ref = None if practice else prior[index, case, key]
                bands = study.solve(series, meta, key, ref, rt)
            elapsed = time.process_time_ns() - t0
            require(saved == bindings() and host() == machine, "runtime restoration")
            result = dict(
                position=i,
                input=study.signature(meta),
                original=None if practice else study.signature(ref),
                bands=bands,
                validation_cpu_ns=elapsed,
                kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                finished=stamp(),
            )
            append(result)
            print(i + 1, "of", len(plan), index, case, key, result["finished"], flush=True)
        require(head["sources"].items() <= sources().items(), "unchanged source files")
        append(dict(completed=len(plan), prefix=sha(output), finished=stamp()))
    print("ECLIPSE_VALIDATION_SHA256", sha(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("group", choices=study.PARTS)
    parser.add_argument("shard", type=int)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--practice", action="store_true")
    run(**vars(parser.parse_args()))
