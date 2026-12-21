"""Untimed comparison of stored fit inputs and freshly prepared visits on this machine."""

import json
import platform
import warnings

import astropy
import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_controls import sample, science, verify
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.infrared_survey.photometry import counts
from examples import infrared_search as app


def compare(v, locked):
    """Recalculate block edges and decisions with stock Astropy, even when flux changed."""
    before = check.arrays(*v)
    fitted = app.fit(v)
    choices, bases = app.detect(v, fitted)
    check.partitions(v, fitted, bases, choices)
    require(before == check.arrays(*v), "unchanged observations")
    changed = dates = flags = score = 0
    errors = []
    for predicted, reference, new, old in zip(
        choices, locked["choices"], fitted, locked["edges"], strict=True
    ):
        require(list(predicted[:2]) == reference[:2], "identity")
        flags += int(predicted.passes != reference[2])
        if old is None:
            require(new is None, "fit availability")
        else:
            changed += sum(int(not np.array_equal(x, y)) for x, y in zip(new, old, strict=True))
        previous = reference[3]
        current = predicted.peak
        if previous is None or current is None:
            dates += int((previous is None) != (current is None))
        else:
            dates += int(list(current[:4]) != previous[:4])
            require(previous[4] > 0, "positive peak")
            score += int(current.score != previous[4])
            errors.append(abs(current.score - previous[4]) / previous[4])
    return dict(
        objects=len(choices),
        changed_edge_arrays=changed,
        changed_variability_flags=flags,
        changed_candidates_or_dates=dates,
        changed_scores=score,
        max_relative_score=max(errors, default=0.0),
    )


def inspect(data):
    locked = data["state"]
    original = app.Visits(*(np.array(x) for x in locked["visits"]))
    ids, rows = sample.source()
    visits, selected = app.prepare(ids, rows)
    require(check.arrays(ids, rows) == data["inputs"]["exposures"], "same observations")
    require(check.arrays(*selected) == data["inputs"]["selection"], "quality cuts")
    for field in ("parents", "times", "offsets", "counts"):
        require(np.array_equal(getattr(visits, field), getattr(original, field)), field)
    summary = dict(
        visits=check.arrays(*visits),
        recorded=check.arrays(*original),
        flux=counts(original.flux, visits.flux),
        error=counts(original.errors, visits.errors),
        original=compare(visits, locked["original"]),
    )
    for level in science.LEVELS:
        label = f"add{level}"
        shifted, starts = science.inject(science.fields(visits), level)
        require(starts == locked[label]["starts"], "injection placement")
        summary[label] = compare(shifted, locked[label])
    return summary


def run():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        d = verify.verify(refit=True)
        result = inspect(d)
    power = np.lib.introspect.opt_func_info(func_name="^power$", signature="float64")
    return dict(
        revision=verify.REVISION,
        journal=verify.JOURNAL,
        host=d["head"]["host"]["model"],
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        local_platform=platform.platform(),
        power=power,
        results=result,
    )


if __name__ == "__main__":
    doc = run()
    require(canonical(doc) == canonical(json.loads(canonical(doc))), "encoding")
    print(json.dumps(doc, sort_keys=True, indent=2, allow_nan=False))
