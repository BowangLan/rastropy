"""Compare mapping only and Rust image sampling on identical M17 observations."""

import gc
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import observe

from benchmarks import m17 as m
from docs.benchmarks.development275 import schedule
from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development290 import run as grid

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "mapping", "sample")
DISTRIBUTIONS = grid.DISTRIBUTIONS
STATIC = (
    *grid.STATIC,
    *(f"docs/benchmarks/development290/{s}.json" for s in m.TIERS),
    *(
        f"docs/benchmarks/development291/{s}"
        for s in ("run.py", "observe.py", "measure.sh", "METHOD.md")
    ),
)
WRAPPERS = (*grid.WRAPPERS, "wcs/_sample.py")
SOURCES = (
    *STATIC,
    *(s for s in grid.SOURCES if s not in STATIC),
    "src/rastropy/wcs/_sample.py",
    "rust/src/wcs_sample.rs",
)
runtime = grid.runtime


def check_routes(arm, tier, data, cpus):
    n = m.TIERS[tier]
    main, sample = (data[k]["route"] for k in ("mosaic", "samples"))
    if arm in ARMS[:2]:
        require(main is sample is None, "stock dispatch")
        return
    for route, count in ((main, n * (3 if n == 8 else 2)), (sample, 2 * n)):
        require(route["restored"] is True and route["sample_fallbacks"] == 0, "sampler")
        require(route["sampled"] == (count if arm == "sample" else 0), "sample count")
    require(main["projected"] == main["parallel"] == main["misses"] == main["stores"] == n, "maps")
    require(main["hits"] == n * (2 if n == 8 else 1), "hits")
    require(main["max_partitions"] == len(cpus), "CPUs")
    require(main["fallbacks"] == main["retained_bytes"] == main["evictions"] == 0, "scope exit")
    require(0 < main["peak_bytes"] <= 256 * 2**20, "memory")
    require(sample["projected"] == sample["cache"] == 0, "uncached sampler")


def worker(site, directory, tier, arm):
    cpus = runtime()
    require(arm in ARMS and "rastropy" not in sys.modules, "admission")
    accelerated = arm in ARMS[2:]
    package = None
    if accelerated:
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

    science, mosaic = observe.mosaic(directory, tier, arm)
    require(canonical(science) == canonical(observe.reference(tier)["mosaic"]), "historical output")
    gc.collect()
    planes, samples = observe.samples(directory, tier, arm, site.parent / "planes")
    require(("rastropy" in sys.modules) == accelerated and runtime() == cpus, "isolation")
    result = dict(
        arm=arm,
        cpus=cpus,
        versions={name: version(name) for name in DISTRIBUTIONS},
        binary=package,
        mosaic=mosaic,
        samples=samples,
        evidence=dict(mosaic=science, planes=planes),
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
    require("rastropy" not in sys.modules, "coordinator imports")
    observe.prepare_planes(directory, tier, out / "planes")
    require("rastropy" not in sys.modules, "stock preparation")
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
