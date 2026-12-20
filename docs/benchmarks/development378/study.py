"""Registration of a fixed, usage-selected comparison of 11 public names."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development378.tasks import HERE, TASKS

VERSIONS = ["7.2.4", "2.5.5"]
SEED = 3782026
MODES = ("stock", "current")
ARMS = tuple(f"{a}{suffix}" for a in MODES for suffix in ("", "2"))
BLOCKS = 12
CALLS = {
    "open": {
        "fits.open|rust|primary": 15,
        "fits.open|rust|image": 30,
        "fits.open|rust|materialize header": 15,
    },
    "read": {"fits.table_read|rust|complete": 1},
    "getdata": {"fits.getdata|rust|unsigned copy": 5},
    "table": {"fits.decode_ascii|rust|fixed width": 1, "table.records|rust|column copies": 1},
    "header": {"fits.getheader|rust|image": 15},
    "sky": {"coordinates.SkyCoord.columns|rust|canonical degrees": 1},
    "getval": {"fits.getval|rust|text": 15},
    "wcs": {"wcs.init|rust|SIP": 20},
    "info": {"fits.info|rust|HDU summaries": 15},
    "scalar": {},
    "unit": {
        "units.parse|rust|generic": 60,
        "units.parse|astropy|reference": 14,
        "units.suggest|rust|same registry": 12,
        "units.suggest|rust|character bound": 2,
    },
    "collect": {
        "Quantity.stack|rust|common unit": 1,
        "Quantity.__new__|rust|collection options": 1,
    },
}
SUPPORT = {
    218: "direct_calls.py",
    229: "raw/calls.json",
    275: "schedule.py",
    296: "frames.json",
    299: "literals.json",
    309: "run.py",
    357: "download.py run.py",
    367: "study.py outcomes.py reference.jsonl",
    368: "collect.py survey.py scan.py notebooks.jsonl revisions.txt",
    370: "observations.py",
    373: "files.json inputs.py outcome.py tasks.py",
    374: "study.py tasks.py outcome.py reference.json",
    375: "tasks.py",
    376: "study.py tasks.py outcome.py reference.json",
    377: "oracle.py outcome.py study.py tasks.py reference.jsonl observed.jsonl",
    378: (
        "forms.py forms.json usage.py selection.py tasks.py inputs.py bindings.py observed.py "
        "outcome.py study.py observed.jsonl run.py negative.py measure.sh METHOD.md sources.txt"
    ),
}
SOURCES = (
    "build.rs",
    "Cargo.lock",
    "Cargo.toml",
    "uv.lock",
    "pyproject.toml",
    "checks/public_api/survey.py",
    "benchmarks/downstream_imports.py",
    ".github/workflows/common-calls.yml",
    *(
        f"examples/{n}.py"
        for n in (
            "common_calls",
            "sdss_redshift_maps",
            "fits_image_reads",
            "fits_open_images",
            "unsigned_fits",
        )
    ),
    *(
        f"docs/benchmarks/development{n}/{name}"
        for n, items in SUPPORT.items()
        for name in items.split()
    ),
)
PACKAGE = tuple((HERE / "sources.txt").read_text().splitlines())


def accelerated(arm):
    require(arm in ARMS, "worker")
    return arm.startswith("current")


def route(arm, tier):
    return CALLS[tier] if accelerated(arm) else {}


def expected(tier):
    raw = (HERE / "observed.jsonl").read_bytes().splitlines()
    require(len(raw) == len(TASKS), "observed coverage")
    return json.loads(raw[TASKS.index(tier)])[tier]


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == len(ARMS) and all(Counter(r) == expected for r in rows), "workers")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS):
        labels = list(ARMS)
        rng.shuffle(labels)
        rows = [[labels[(i + k) % 4] for k in (0, 1, 3, 2)] for i in range(4)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
