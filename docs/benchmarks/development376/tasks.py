"""Public observations and declared workloads, in execution order."""

from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development373.inputs import files, names
from docs.benchmarks.development375.tasks import ALL, PALOMAR

HERE = Path(__file__).resolve().parent
M13 = tuple("inputs/" + s for s in names("m13"))
JWST = tuple("inputs/" + s for s in names("jwst"))
BIAS = ALL[:6]


class Task(NamedTuple):
    paths: tuple[str, ...]
    title: str
    batch: int = 1


TASKS = {
    "m13": Task(M13, "M13 · read five images", 2),
    "m13_copy": Task(M13, "M13 · disable mapping", 2),
    "m13_headers": Task(M13, "M13 · include headers", 2),
    "stack": Task(M13, "M13 · sum and save"),
    "jwst": Task(JWST, "JWST · read 15 DQ arrays"),
    "jwst_copy": Task(JWST, "JWST · disable mapping"),
    "jwst_headers": Task(JWST, "JWST · include headers"),
    "flags": Task(JWST, "JWST · count bad pixels"),
    "jwst_five": Task(JWST, "JWST · read all five planes"),
    "vv124": Task(("frames/ccd.043.0.fits",), "Palomar · VV124", 2),
    "bias6": Task(BIAS, "Palomar · read six biases"),
    "bias6_copy": Task(BIAS, "Palomar · disable mapping"),
    "mean6": Task(BIAS, "Palomar · mean and save"),
    "all24": Task(ALL, "Palomar · read 24 frames"),
    "all24_copy": Task(ALL, "Palomar · 24 without mapping"),
    "qc24": Task(ALL, "Palomar · inspect levels"),
}
BATCH = {k: v.batch for k, v in TASKS.items()}
FILES = {k: len(v.paths) for k, v in TASKS.items()}
CALLS = FILES | {"jwst_five": 75}
HEADERS = {"m13_headers", "jwst_headers"}
PRIVATE = {"m13_copy", "jwst_copy", "bias6_copy", "all24_copy"}
JOBS = {"stack", "flags", "mean6", "qc24"}


def options(tier):
    kw = {}
    if TASKS[tier].paths == JWST:
        kw["ext"] = 3
    if tier in HEADERS:
        kw["header"] = True
    if tier in PRIVATE:
        kw["memmap"] = False
    return kw


def expected():
    doc = files()
    result = {"frames/" + k: dict(bytes=17179200, sha256=v) for k, v in PALOMAR.items()}
    for path in (*M13, *JWST):
        result[path] = {k: doc[Path(path).name][k] for k in ("bytes", "sha256")}
    require(
        len(result) == 44 and set(result) == {p for t in TASKS.values() for p in t.paths}, "set"
    )
    return result


def identity(folder, tier=None):
    doc = expected()
    result = {}
    for name in TASKS[tier].paths if tier else doc:
        path = folder / name
        result[name] = dict(bytes=path.stat().st_size, sha256=sha(path))
        require(result[name] == doc[name], name)
    return result
