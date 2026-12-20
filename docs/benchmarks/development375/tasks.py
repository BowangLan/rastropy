"""Declared workload sizes, file order and public experiment profiles."""

import json
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development373.inputs import WFC, files, names

HERE = Path(__file__).resolve().parent
LFC = HERE.parent / "development296/frames.json"
PALOMAR = json.loads(LFC.read_bytes())
ALL = tuple(f"frames/{name}" for name in sorted(PALOMAR))
TESS = tuple(f"inputs/{name}" for name in names("tess"))
require(len(ALL) == 24 and len(TESS) == 10, "frame count")


class Task(NamedTuple):
    paths: tuple[str, ...]
    ext: int = 0
    contrast: float = 0.25
    each: bool = False
    dq: bool = False

    @property
    def fits(self):
        return len(self.paths) if self.each else 1


MEMORY = {
    "horse": Task(("inputs/HorseHead.fits",)),
    "vv124": Task(("frames/ccd.043.0.fits",)),
    "flat3": Task(tuple(f"frames/ccd.0{i}.0.fits" for i in range(14, 17))),
    "dark3": Task(tuple(f"frames/darks/ccd.0{i}.0.fits" for i in range(13, 16))),
    "bias6": Task(ALL[:6]),
    "each6": Task(ALL[:6], each=True),
    "all24": Task(ALL),
    "each24": Task(ALL, each=True),
    "hst": Task((f"inputs/{WFC}",), 1),
    "hst_masked": Task((f"inputs/{WFC}",), 1, 0.1, dq=True),
    "tess": Task(TESS[:1], 1, 0.2),
    "tess_cube": Task(TESS, 1, 0.4),
}
SHEETS = {
    "sheet_vv124": "vv124",
    "sheet_bias6": "bias6",
    "sheet_each6": "each6",
    "sheet_all24": "all24",
    "sheet_each24": "each24",
    "sheet_tess": "tess_cube",
}
TASKS = {**MEMORY, **{k: MEMORY[v] for k, v in SHEETS.items()}}
# Each visit has the same number of separately clocked invocations in all arms.
BATCH = {k: 1 for k in TASKS} | {"horse": 16, "vv124": 4, "hst": 2, "tess": 3}


def expected():
    docs = files()
    manifest = {
        "frames/" + key: dict(bytes=17179200, sha256=value) for key, value in PALOMAR.items()
    }
    for name in (WFC, "HorseHead.fits", *names("tess")):
        manifest["inputs/" + name] = {k: docs[name][k] for k in ("bytes", "sha256")}
    require(
        len(manifest) == 36 and set(manifest) == {p for s in TASKS.values() for p in s.paths},
        "workload coverage",
    )
    return manifest


def identity(folder, spec=None):
    result = {}
    full = expected()
    for key in spec.paths if spec else full:
        path = folder / key
        info = dict(bytes=path.stat().st_size, sha256=sha(path))
        require(info == full[key], key)
        result[key] = info
    return result
