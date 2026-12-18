"""Balanced confirmation using the unchanged SDSS visits on four hosts."""

import random
import sys
from pathlib import Path

from docs.benchmarks.development334 import measure

SEED = 334202612
EXTRA = (
    "docs/benchmarks/development334/confirm.py",
    "docs/benchmarks/development334/CONFIRM.md",
    ".github/workflows/sdss-records.yml",
)
TIERS = tuple(measure.SIZES)
HOSTS = 4
ROUNDS = 12


def schedule(slot, size):
    rng = random.Random(SEED + 10 * slot + TIERS.index(size))
    timed = []
    for _ in range(2):
        block = list(measure.ORDER[1:])
        rng.shuffle(block)
        timed.extend(block)
    return (measure.ARMS, *timed)


if __name__ == "__main__":
    number = int(sys.argv[1])
    if number not in range(HOSTS):
        raise ValueError("host")
    tier = TIERS[(number + int(sys.argv[2])) % len(TIERS)]
    # Each interpreter runs exactly one size, with one unscored triplet.
    measure.ORDER = schedule(number, tier)
    measure.FILES = (*measure.FILES, *EXTRA)
    measure.run(tier, Path(sys.argv[3]), Path(sys.argv[4]) / f"{tier}.json")
