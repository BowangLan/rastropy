"""Measure header copy, HDU construction and the full Palomar FITS round trip."""

import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

from benchmarks import lfc_fits as lfc
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "current")
TASKS = ("copy", "hdu", "pipeline")
FILES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/lib.rs",
    "rust/src/fits_header_copy.rs",
    "rust/src/fits_image.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_config.py",
    "src/rastropy/_fits_header_copy.py",
    "src/rastropy/_fits_image.py",
    "benchmarks/lfc_fits.py",
    "docs/benchmarks/development236/inputs.json",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development296/detectors.py",
    ".github/workflows/header-copy.yml",
    *("docs/benchmarks/development340/" + f for f in ("run.py", "measure.sh", "METHOD.md")),
)


def fingerprint(fields):
    return hashlib.sha256(
        json.dumps(fields, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def metadata(h):
    # Do not request value, comment or image when inspecting lazy card state.
    entries = [[(k, type(v).__name__, repr(v)) for k, v in vars(c).items()] for c in h.cards]
    return (h._modified, entries, list(h._keyword_indices.items()), list(h._rvkc_indices.items()))


def observe(task, frames, results):
    if task == "pipeline":
        return fingerprint([lfc.observe_one(task, v) for v in results])
    content = []
    for src, entry in zip(frames, results, strict=True):
        target = entry if task == "copy" else entry[0].header
        require(type(target) is lfc.fits.Header and target is not src.header, "header copy")
        require(not set(map(id, target.cards)).intersection(map(id, src.header.cards)), "card copy")
        row = [metadata(target), lfc.header(target)]
        if task == "hdu":
            require(len(entry) == 1 and entry[0].data is src.data, "primary pixels")
            row.append(lfc.array(entry[0].data))
        content.append(row)
    return fingerprint(content)


def batch(n, task):
    return 1 if task == "pipeline" else max(1, (192 if task == "copy" else 24) // n)


def measure(lib, arm, files, frames, task, warm):
    count = batch(len(files), task)

    def one():
        if task == "copy":
            return [c.header.copy() for c in frames]
        if task == "hdu":
            return [c.to_hdu() for c in frames]
        return lfc.compute(files, "pipeline", None)

    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib and warm else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        wall = time.perf_counter_ns()
        with ExitStack() as stack:
            if lib and task == "pipeline":
                stack.enter_context(lib.accelerate_fits())
            if arm == "current":
                stack.enter_context(lib.accelerate_fits_header_copies())
            for _ in range(count):
                results = one()
        wall = time.perf_counter_ns() - wall
        cpu = time.process_time_ns() - cpu
    messages = [
        (w.category.__name__, str(w.message), Path(w.filename).name, w.lineno) for w in seen
    ]
    return dict(
        wall=wall,
        cpu=cpu,
        count=count,
        observed=observe(task, frames, results),
        warnings=messages,
        calls={"|".join(k): v for k, v in (calls or {}).items()},
    )


def state(frames):
    return fingerprint([(metadata(c.header), lfc.array(c.data)) for c in frames])


def worker(folder, tier, arm):
    from astropy import units as u
    from astropy.nddata import CCDData
    from astropy.utils import iers

    require("rastropy" not in sys.modules, "baseline import")
    lib = None
    native = None
    if arm in ARMS[2:]:
        import rastropy as lib
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release")
        native = sha(Path(_native.__file__))

    iers.conf.auto_download = False
    files = lfc.paths(folder, tier)
    require(all(lfc.sha(p) == lfc.PINS[p.name] for p in files), "Palomar inputs")
    frames = [CCDData.read(p, unit=u.adu) for p in files]
    original = lfc.fits.Header.copy
    initial = state(frames)
    with patch.object(lfc._ValidHDU, "_get_timestamp", lfc.clock):
        for cmd in sys.stdin:
            tasks = {t: measure(lib, arm, files, frames, t, int(cmd) == 0) for t in TASKS}
            require(state(frames) == initial, "source state")
            require(lfc.methods() == lfc.OLD and lfc.fits.Header.copy is original, "restore")
            record = dict(
                arm=arm,
                native=native,
                tasks=tasks,
                source=initial,
                restored=True,
                cpu=sorted(os.sched_getaffinity(0)),
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                versions=[lfc.astropy.__version__, lfc.np.__version__],
            )
            print(json.dumps(record, allow_nan=False), flush=True)


def sources():
    return {f: sha(ROOT / f) for f in FILES}


def run(out, tier):
    record = dict(
        host=host(), job=os.environ.get("GITHUB_RUN_ID"), tier=tier, sources=sources(), rounds=[]
    )
    (native,) = (out / "site/rastropy").glob("_native*.so")
    record["native"] = sha(native)
    (wheel,) = (out / "wheels").glob("*.whl")
    record["wheel"] = sha(wheel)
    dst = out / (tier + ".json")
    require(not dst.exists(), "fresh run")
    procs = {}
    with ExitStack() as stack:
        for arm in ARMS:
            path = [str(ROOT)]
            if arm in ARMS[2:]:
                path.insert(0, str(out / "site"))
            procs[arm] = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, "-Bs", str(HERE / "run.py"), str(out / "frames"), tier, arm],
                    env=dict(os.environ, PYTHONPATH=os.pathsep.join(path)),
                    text=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
            )
        for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
            rows = []
            for arm in order:
                p = procs[arm]
                print(i, file=p.stdin, flush=True)
                item = json.loads(p.stdout.readline())
                if not i and arm == "stock":
                    reference = item
                require(item["arm"] == arm and item["source"] == reference["source"], "input")
                require(item["native"] == (record["native"] if arm in ARMS[2:] else None), "wheel")
                for t, r in item["tasks"].items():
                    require(r["observed"] == reference["tasks"][t]["observed"], "changed " + t)
                    require(r["warnings"] == reference["tasks"][t]["warnings"], "changed warnings")
                    if arm == "current" and not i:
                        require(
                            r["calls"].get("fits.Header.copy|rust|shallow cards", 0) > 0,
                            "no copies",
                        )
                rows.append(item)
            record["rounds"].append(rows)
            print(tier, i, order, flush=True)
        for p in procs.values():
            p.stdin.close()
            require(p.wait() == 0, "worker exit")
    require(record["sources"] == sources(), "sources")
    dst.write_text(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    require(__debug__, "assertions required")
    if len(sys.argv) == 4:
        worker(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    else:
        run(Path(sys.argv[1]), sys.argv[2])
