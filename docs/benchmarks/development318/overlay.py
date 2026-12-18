"""Compare two clean stock processes, the previous six scopes and WCSAxes."""

import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from docs.benchmarks.development275 import schedule

HERE = Path(__file__).resolve().parent
ROOT = schedule.ROOT
PRIOR = HERE.parent / "development300"
sys.path.insert(0, str(PRIOR))
from study import GUIDES, RADIO, RUNTIME, check_files, files, replay  # noqa: E402

ARMS = ("stock", "control", "previous", "current")
OP = "wcsaxes.CoordinateTransform.transform"
require = schedule.require
sha = schedule.sha


def read(path):
    return json.loads(path.read_bytes())


def encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def ordered(name):
    return [list(ARMS), *schedule.orders(ARMS, 4 if name == "tutorial" else 2)]


def sources():
    paths = [
        *(HERE / p for p in ("overlay.py", "measure.sh", "METHOD.md")),
        *(PRIOR / p for p in ("worker.py", "study.py")),
        *(RADIO / p for p in ("replay.py", "pyproject.toml", "uv.lock")),
        HERE.parent / "development275/schedule.py",
        *(
            ROOT / p
            for p in (
                "Cargo.toml",
                "Cargo.lock",
                "pyproject.toml",
                "build.rs",
                "uv.lock",
                "rust/src/wcs_overlay.rs",
                "rust/src/short_stack_mad.rs",
                "rust/src/lib.rs",
                "src/rastropy/__init__.py",
                "src/rastropy/_wcs_overlay.py",
                "src/rastropy/_config.py",
                ".github/workflows/wcs-overlays.yml",
            )
        ),
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def visit(folder, name, arm, trace):
    from worker import tutorial

    require(__debug__ and "rastropy" not in sys.modules, "stock isolation")
    versions = [
        platform.python_version(),
        *(version(k) for k in ("astropy", "numpy", "spectral-cube", "reproject", "matplotlib")),
    ]
    require(versions == RUNTIME and version("pyerfa") == "2.0.1.5", "versions")
    active = arm in ("previous", "current")
    binary = package = None
    if active:
        sys.path.insert(0, str(folder / "site"))
        import rastropy as package
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release")
        binary = sha(Path(_native.__file__))
        for file in ("_wcs_overlay.py", "__init__.py", "_config.py"):
            require(
                sha(Path(package.__file__).with_name(file)) == sha(ROOT / "src/rastropy" / file),
                file,
            )
    before = replay.SCOPES
    if arm == "current":
        replay.SCOPES = (*before, "wcs_overlays")
    try:
        # The existing worker enables spectral_cube in its "current" mode.
        row = tutorial(folder, name, "current" if active else arm, package, trace)
    finally:
        replay.SCOPES = before
    from astropy.visualization.wcsaxes.transforms import CoordinateTransform as C

    require(
        C.transform is C.transform_non_affine and not hasattr(C.transform, "__wrapped__"), "restore"
    )
    require(("rastropy" in sys.modules) == active, "module isolation")
    calls = row.pop("dispatch")
    require(not calls or trace and active, "untraced dispatch")
    routes = {(op, kind, reason): n for op, kind, reason, n in calls}
    if arm == "current" and trace:
        require(routes.get((OP, "rust", "rotation"), 0) > 0, "missing overlay")
    return dict(
        arm=arm,
        trace=trace,
        versions=versions,
        binary=binary,
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        cpu=sorted(os.sched_getaffinity(0)),
        dispatch=calls,
        **row,
    )


def run(folder, name):
    require(name in GUIDES and __debug__, "guide")
    check_files(folder, name)
    (wheel,) = (folder / "wheels").glob("*.whl")
    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    doc = dict(
        host=schedule.host(),
        sources=sources(),
        task=name,
        inputs=files(name),
        wheel=sha(wheel),
        native=sha(binary),
        complete=False,
        rounds=[],
    )
    target = folder / "run.json"
    require(not target.exists(), "fresh output")

    def save():
        stage = folder / "writing.tmp"
        stage.write_bytes(encode(doc) + b"\n")
        stage.replace(target)

    save()
    for i, order in enumerate(ordered(name)):
        group = dict(index=i, order=order, samples={})
        doc["rounds"].append(group)
        for arm in order:
            dest = folder / f"{i}-{arm}.json"
            subprocess.run(
                [
                    sys.executable,
                    "-sB",
                    str(HERE / "overlay.py"),
                    str(folder),
                    name,
                    arm,
                    str(i),
                    str(dest),
                ],
                check=True,
                cwd=ROOT,
                env=dict(os.environ, PYTHONPATH=str(ROOT)),
            )
            v = read(dest)
            observation = v.pop("observed")
            if i == 0 and arm == "stock":
                doc["baseline"] = observation
            require(v["cpu"] == doc["host"]["cpus"], "CPU")
            require(
                v["binary"] == (doc["native"] if arm in ("previous", "current") else None), "binary"
            )
            require(observation == doc["baseline"], "changed science or figures")
            v["digest"] = hashlib.sha256(encode(observation)).hexdigest()
            group["samples"][arm] = v
            print(i, arm, round(v["ns"]["total"] / 1e9, 4), flush=True)
            save()
    check_files(folder, name)
    require(doc["host"] == schedule.host() and doc["sources"] == sources(), "runtime changed")
    doc["complete"] = True
    save()


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 3:
        run(folder, sys.argv[2])
    else:
        with Path(sys.argv[5]).open("xb") as f:
            f.write(encode(visit(folder, sys.argv[2], sys.argv[3], int(sys.argv[4]) == 0)))
