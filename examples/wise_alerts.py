"""Choose when to review consecutive two-band WISE alerts, one visit at a time."""

import argparse
import csv
import math
from pathlib import Path
from typing import NamedTuple

from astropy.stats import bayesian_blocks

from examples import wise_history as history


class Reading(NamedTuple):
    w1: float
    w2: float
    e1: float
    e2: float


class State(NamedTuple):
    # The last report in the current episode, or None outside an episode.
    ever: bool = False
    last: Reading | None = None


class Notice(NamedTuple):
    every: bool
    first: bool
    start: bool
    rise: bool


def reading(visits, j):
    return Reading(*(float(v[j]) for v in (*visits.flux, *visits.errors)))


def decide(state, alert, current):
    """Return the next state and four choices. Keep one immutable state per source."""
    if not alert:
        return State(state.ever), Notice(False, False, False, False)
    previous = state.last
    send = previous is None or (
        current.w1 - previous.w1 > 5 * math.hypot(current.e1, previous.e1)
        and current.w2 - previous.w2 > 5 * math.hypot(current.e2, previous.e2)
    )
    return State(True, current if send else previous), Notice(
        True, not state.ever, previous is None, send
    )


def reports(visits, updates):
    """Require every decision in order, including visits without a flag."""
    history.check(visits)
    stream = iter(updates)
    messages = []
    for i, parent in enumerate(visits.parents):
        state = State()
        a, b = map(int, visits.offsets[i : i + 2])
        for j in range(a + 2, b):
            u = next(stream, None)
            if u is None or u[:3] != (parent, j - a, visits.times[j]):
                raise ValueError("missing or misaligned visit decision")
            state, report = decide(state, u.alert, reading(visits, j))
            messages.append(report)
    if any(True for _ in stream):
        raise ValueError("unexpected extra visit decision")
    return messages


def run(visits, output, blocks=bayesian_blocks):
    histories = history.fit(visits, blocks)
    _, updates = history.compare(visits, histories)
    messages = reports(visits, updates)
    with output.open("x", newline="", encoding="ascii") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("parent", "visit", "mjd", *Notice._fields))
        for update, result in zip(updates, messages, strict=True):
            writer.writerow((*update[:3], *map(int, result)))
    return {key: sum(r[j] for r in messages) for j, key in enumerate(Notice._fields)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    methods = parser.add_mutually_exclusive_group()
    methods.add_argument("--rust", action="store_true", help="Use Rastropy for Bayesian Blocks")
    methods.add_argument("--single-block", action="store_true", help="Use all earlier visits")
    parser.add_argument("output", type=Path, help="New CSV file containing all decisions")
    opts = parser.parse_args()
    from docs.benchmarks.infrared_alerts.search import visits

    blocks = None if opts.single_block else bayesian_blocks
    if opts.rust:
        from rastropy.stats import bayesian_blocks as blocks
    for key, count in run(visits(), opts.output, blocks).items():
        print(key, count)


if __name__ == "__main__":
    main()
