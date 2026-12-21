"""Check each report against an independently reconstructed sequence of episodes."""

import argparse
import itertools
import math
import tempfile
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.wise_history import audit
from docs.benchmarks.wise_history import verify as old
from examples import wise_alerts as app
from examples import wise_history as history

HERE = Path(__file__).resolve().parent
POLICIES = app.Notice._fields


def rises(visits, previous, current):
    """Index into the original fluxes, independently of any online state."""
    for k, value in enumerate(current[:2]):
        delta = value - float(visits.flux[k, previous])
        one = float(visits.errors[k, previous])
        both = math.hypot(one, current[2 + k])
        if delta <= 5.0 * both:
            return False
    return True


def reconstruct(v, flags):
    """Group the flags into runs. Directly search each suffix for its next report."""
    reports = np.zeros((len(v.times), 4), dtype=bool)
    reports[:, 0] = flags
    for a, b in zip(v.offsets[:-1], v.offsets[1:], strict=True):
        indices = np.flatnonzero(flags[a:b]) + a
        require(not len(indices) or indices[0] >= a + 2, "at least two visits in the past")
        reports[indices[:1], 1] = True
        for _, group in itertools.groupby(enumerate(indices), key=lambda pair: pair[1] - pair[0]):
            run = [idx for _, idx in group]
            reports[run[0], 2] = True
            first = run[0]
            reports[first, 3] = True
            for j in run[1:]:
                if rises(v, first, app.reading(v, j)):
                    reports[j, 3] = True
                    first = j
    return reports


def validate(v, updates):
    """Compare the independent run grouping with the online reports in source order."""
    stream = app.reports(v, updates)
    slots = np.fromiter((j for _, _, j in audit.indices(v)), dtype=np.int64)
    flags = np.zeros(len(v.times), dtype=bool)
    flags[slots] = [u.alert for u in updates]
    result = reconstruct(v, flags)
    require(
        np.array_equal(np.asarray(stream, dtype=bool).reshape(-1, 4), result[slots]),
        "episodes and rises",
    )
    nested = result[:, [1, 2, 3, 0]]
    require(not np.any(nested[:, :-1] & ~nested[:, 1:]), "nested report sets")
    return result


def rerun(v, original, measures):
    """Regenerate every output with stock Astropy, a direct import and the scope."""
    import rastropy as rt
    from rastropy.stats import bayesian_blocks as direct

    before = tuple(a.tobytes() for a in v)
    paths = {
        "plain": None,
        "astropy": history.bayesian_blocks,
        "direct": direct,
        "scope": history.bayesian_blocks,
    }
    expected = [validate(v, u) for _, u in original]
    with tempfile.TemporaryDirectory() as folder:
        for name, blocks in paths.items():
            if name == "scope":
                with rt.capture_dispatch(details=True) as routes, rt.accelerate_bayesian_blocks():
                    histories = history.fit(v, blocks)
            else:
                with rt.capture_dispatch(details=True) as routes:
                    histories = history.fit(v, blocks)
            if name in ("direct", "scope"):
                require(
                    dict(routes) == {("stats.bayesian_blocks", "rust", "measures"): 17978},
                    "all calls used Rust",
                )
            else:
                require(not routes, "unaltered baseline")
            bases, updates = history.compare(v, histories)
            path = Path(folder) / (name + ".csv")
            history.save(path, updates)
            sig = audit.fingerprint(v, histories, bases, updates, path)
            require(sig == measures["checks"][name]["result"], "archived edges and decisions")
            require(
                np.array_equal(validate(v, updates), expected[int(name != "plain")]),
                "identical notifications",
            )
            require(tuple(a.tobytes() for a in v) == before, "unchanged visits")
            print(name, sig["boundaries"], sig["updates"], "visits verified", flush=True)


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--git", action="store_true")
    rerun(*old.read(git=options.parse_args().git))
