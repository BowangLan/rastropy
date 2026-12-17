"""One unscored dispatch check, then seeded balanced rounds on one CPU."""

import hashlib
import itertools
import json
import random
import sys
from pathlib import Path

from docs.benchmarks.development275 import schedule

HERE = Path(__file__).resolve().parent
ROOT = schedule.ROOT
RADIO = HERE.parent / "development264/radio"
sys.path.insert(0, str(RADIO))
import replay  # noqa: E402

require = schedule.require
sha = schedule.sha
SEED = 3002026
GUIDES = ("tutorial", "hhli")
SHAPES = {"medium": [226, 38, 57], "large": [226, 150, 150], "super": [450, 150, 150]}
TASKS = (*GUIDES, *SHAPES)
METHODS = ("auto", "slice", "ray")
STATIC = ("study.py", "worker.py", "driver.py", "measure.sh", "METHOD.md")
RUNTIME = ["3.12.16", "7.2.4", "2.5.5", "0.7.0", "0.21.0", "3.10.9"]


def read(path):
    return json.loads(path.read_bytes())


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def arms(task):
    require(task in TASKS, "task")
    return (
        ("stock", "control", "previous", "current")
        if task in GUIDES
        else ("stock", "control", "current")
    )


def orders(task):
    first = list(arms(task))
    if task in GUIDES:
        following = schedule.orders(first, 2)
    else:
        following = list(map(list, itertools.permutations(first))) * 2
        random.Random(SEED).shuffle(following)
    return [first, *following]


def files(task):
    return {key: d for key, d in replay.SOURCES.items() if key != "hhli.fits" or task == "hhli"}


def check_files(folder, task):
    for name, expected in files(task).items():
        with (folder / name).open("rb") as src:
            require(hashlib.file_digest(src, "sha256").hexdigest() == expected, "input " + name)


def manifest():
    sources = [
        *(HERE / name for name in STATIC),
        *(RADIO / name for name in ("pyproject.toml", "uv.lock", "replay.py", "compare.py")),
        HERE.parent / "development275/schedule.py",
        *(
            ROOT / name
            for name in (
                "pyproject.toml",
                "Cargo.toml",
                "build.rs",
                "uv.lock",
                "Cargo.lock",
                "rust/src/cube_moments.rs",
                "rust/src/lib.rs",
                "rust/src/short_stack_mad.rs",
                "src/rastropy/__init__.py",
                "src/rastropy/_cube_moments.py",
                "src/rastropy/_config.py",
                ".github/workflows/cube-moments.yml",
            )
        ),
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in sources}
