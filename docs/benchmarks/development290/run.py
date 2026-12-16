"""Paired serial and parallel mappings with the unchanged M17 observers."""

import gc
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from benchmarks import m17 as m
from docs.benchmarks.development275 import schedule
from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development286 import run as serial

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "serial", "parallel")
DISTRIBUTIONS = (
    "astropy",
    "numpy",
    "reproject",
    "scipy",
    "matplotlib",
    "pyvo",
    "shapely",
    "pyerfa",
)
STATIC = (
    *(s for s in serial.SOURCES if s.startswith(("docs/", "benchmarks/"))),
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development269/consumer/pyproject.toml",
    *(f"docs/benchmarks/development290/{f}" for f in ("run.py", "measure.sh", "METHOD.md")),
)
WRAPPERS = ("__init__.py", "wcs/_mapping.py", "wcs/_grid.py", "wcs/_reuse.py", "wcs/__init__.py")
SOURCES = (
    *STATIC,
    *(s for s in serial.SOURCES if s not in STATIC),
    "rust/src/short_stack_mad.rs",
    "src/rastropy/wcs/__init__.py",
    "src/rastropy/wcs/utils.py",
    "src/rastropy/_config.py",
    "pyproject.toml",
    "uv.lock",
)


def runtime():
    cpus = sorted(os.sched_getaffinity(0))
    require(2 <= len(cpus) <= 4, "select two to four logical CPUs")
    require(schedule.ENV.items() <= os.environ.items(), "runtime controls")
    require(platform.python_version() == "3.12.16" and __debug__, "interpreter")
    return cpus


def check_routes(arm, tier, data, cpus):
    n = m.TIERS[tier]
    for phase, count in (("mosaic", n), ("mapping", 1), ("changing", n)):
        route = data[phase]["route"]
        if arm in ARMS[:2]:
            require(route is None, "unexpected dispatch")
            continue
        require(route["restored"] and route["projected"] == count, "dispatch")
        require(route["fallbacks"] == 0 and route["retained_bytes"] == 0, "scope exit")
        require(route["evictions"] == 0, "eviction")
        copies = 2 if phase == "mosaic" and n == 8 else 1
        if phase == "changing":
            require(route["stores"] == route["hits"] == route["peak_bytes"] == 0, "no cache")
        else:
            require(route["stores"] == count and route["hits"] == count * copies, "cache")
            require(0 < route["peak_bytes"] <= 256 * 2**20, "retention")
        if arm == "serial":
            require(route["parallel"] == 0 and route["max_partitions"] == 1, "serial")
        elif phase == "mosaic":
            require(
                1 <= route["parallel"] <= count and 2 <= route["max_partitions"] <= len(cpus),
                "mosaic workers",
            )
        else:
            require(route["parallel"] == count and route["max_partitions"] == len(cpus), "workers")


def worker(site, directory, tier, arm):
    cpus = runtime()
    require(arm in ARMS and "rastropy" not in sys.modules, "admission")
    accelerated = arm in ARMS[2:]
    role = "current" if accelerated else arm
    package = None
    scopes = []
    if accelerated:
        import rastropy
        from rastropy import _native
        from rastropy.wcs import _grid

        binary = Path(_native.__file__).resolve()
        require(binary.parent == (site / "rastropy").resolve(), "wheel location")
        require(_native.build_info()["profile"] == "release" and _grid.ready(), "native backend")
        for filename in WRAPPERS:
            require(
                sha(binary.parent / filename) == sha(ROOT / "src/rastropy" / filename), filename
            )
        package = sha(binary)

    def scope(selected, cached):
        require(selected == role, "observer role")
        ctx = rastropy.accelerate_pixel_mappings(
            reproject=cached,
            max_bytes=256 * 2**20 if cached else 0,
            workers=1 if arm == "serial" else None,
        )
        scopes.append(ctx)
        return ctx

    def record(result):
        observed, stats = result
        if accelerated:
            (ctx,) = scopes
            scopes.clear()
            stats["route"].update(
                parallel=ctx.parallel,
                max_partitions=ctx.max_partitions,
                fallbacks=ctx.fallbacks,
                evictions=ctx.evictions,
                retained_bytes=ctx.retained_bytes,
            )
        return observed, stats

    # Use the original observers, changing only the scope factory.
    factory = scope if accelerated else serial.scope
    n = m.TIERS[tier]
    with patch.object(serial, "scope", factory):
        science, mosaic = record(serial.measure(serial.prior.mosaic, directory, tier, role, n))
        gc.collect()
        coordinates, mapping = record(
            serial.measure(serial.prior.mapping, directory, tier, role, 1)
        )
        gc.collect()
        planes, changing = record(serial.changing(directory, tier, role))
    require(planes[0] == coordinates["base"], "first detector")
    require(("rastropy" in sys.modules) == accelerated and runtime() == cpus, "isolation")
    result = dict(
        arm=arm,
        cpus=cpus,
        versions={name: version(name) for name in DISTRIBUTIONS},
        binary=package,
        mosaic=mosaic,
        mapping=mapping,
        changing=changing,
        evidence=dict(mosaic=science, mapping=coordinates, detectors=planes),
    )
    check_routes(arm, tier, result, cpus)
    sys.stdout.buffer.write(canonical(result))


def measure(out, directory, tier):
    cpus = runtime()
    m.prepare(directory, False)
    host = dict(
        cpus=cpus,
        python=platform.python_version(),
        platform=platform.platform(),
        model=next(
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        environment=schedule.ENV,
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    )
    (wheel,) = (out / "wheels").glob("*.whl")
    (native,) = (out / "site/rastropy").glob("_native*.so")
    doc = dict(
        host=host,
        tier=tier,
        wheel=sha(wheel),
        binary=sha(native),
        inputs={f: sha(directory / f) for f in m.manifest()},
        sources={s: sha(ROOT / s) for s in SOURCES},
        rounds=[],
    )
    raw = out / "raw"
    raw.mkdir()
    for i, order in enumerate([list(ARMS), *orders(ARMS, 2)]):
        entries = {}
        for arm in order:
            path = [str(ROOT)]
            if arm in ARMS[2:]:
                path.insert(0, str(out / "site"))
            child = subprocess.run(
                [sys.executable, "-sB", __file__, str(out), str(directory), tier, arm],
                cwd=ROOT,
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(path)),
                stdout=subprocess.PIPE,
                check=True,
                timeout=600,
            )
            (raw / f"{i}-{arm}.json").write_bytes(child.stdout)
            row = json.loads(child.stdout)
            require(row["arm"] == arm and row["cpus"] == cpus, "worker")
            require(row["binary"] == (doc["binary"] if arm in ARMS[2:] else None), "binary")
            evidence = row.pop("evidence")
            require(row["versions"] == doc.setdefault("versions", row["versions"]), "dependencies")
            require(evidence == doc.setdefault("reference", evidence), "changed observations")
            row["observed"] = m.digest(canonical(evidence))
            check_routes(arm, tier, row, cpus)
            entries[arm] = row
            print(tier, i, arm, row["mosaic"]["wall"] / 1e9, row["mosaic"]["route"], flush=True)
        doc["rounds"].append(dict(order=order, entries=entries))
    m.prepare(directory, False)
    require(doc["sources"] == {s: sha(ROOT / s) for s in SOURCES}, "source changes")
    with (out / "measurements.json").open("xb") as f:
        f.write(canonical(doc))


if __name__ == "__main__":
    root, samples, size = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
    if len(sys.argv) == 5:
        worker(root / "site", samples, size, sys.argv[4])
    else:
        measure(root, samples, size)
