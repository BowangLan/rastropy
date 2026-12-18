"""Compare both CCD arithmetic revisions, errors alone and independent stock controls."""

import json
import random
import sys
from pathlib import Path
from unittest.mock import patch

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development325 import run as protocol
from docs.benchmarks.development327 import run as study

HERE = Path(__file__).resolve().parent
PRIOR = "84c165de03f4c81452afa15f4c2cb23b473e1f67"
ARMS = (*study.ARMS, "baseline")
BLOCKS = dict(guide=4, medium=2, large=2, super=1)
SOURCES = (
    *study.SOURCES,
    "docs/benchmarks/development328/run.py",
    "docs/benchmarks/development328/METHOD.md",
    ".github/workflows/ccd-tiles.yml",
)
batches, canonical, digest = study.batches, study.canonical, study.digest


def orders(arms, blocks):
    # Five treatments require the reverse sequences as well to balance
    # first-order carryover. Each ordered pair occurs twice in a block.
    rng = random.Random(3282026)
    schedule = []
    for _ in range(blocks):
        names = list(arms)
        rng.shuffle(names)
        rows = [[names[(i + d) % 5] for d in (0, 1, 4, 2, 3)] for i in range(5)]
        rows += [row[::-1] for row in rows]
        rng.shuffle(rows)
        schedule.extend(rows)
    return schedule


def underlying(arm):
    return "current" if arm == "baseline" else arm


def route(case, arm):
    return study.route(case, underlying(arm))


def events(case, arm="current"):
    return study.events(case, underlying(arm))


def baseline(out):
    return out / "baseline"


def measure(out, tier, file):
    (binary,) = (baseline(out) / "src/rastropy").glob("_native*.so")
    old = sha(binary)
    require((baseline(out) / "REVISION").read_text().strip() == PRIOR, "wrong baseline checkout")
    with patch.multiple(
        protocol, HERE=HERE, SOURCES=SOURCES, events=events, ARMS=ARMS, BLOCKS=BLOCKS, orders=orders
    ):
        protocol.run(out, tier, file)

    doc = json.loads((out / "records" / f"{tier}.json").read_bytes())
    require(old == sha(binary) == doc["processes"]["baseline"]["binary"], "prior build changed")
    require(old != doc["processes"]["current"]["binary"], "same extension")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve())
    require(args[1] in BLOCKS, "unknown tier")
    if len(sys.argv) == 4:
        measure(*args)
    else:
        arm = sys.argv[4]
        require(arm in ARMS, "unknown arm")
        if arm == "baseline":
            study.ROOT = baseline(args[0])
            sys.path.insert(0, str(study.ROOT / "src"))
        study.worker(*args, underlying(arm))
