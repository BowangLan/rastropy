"""Reproduce calendar outcomes from authenticated selections or rerun the full checker."""

import json
import lzma
from typing import NamedTuple

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_cadence import search, study, verify, windows
from docs.benchmarks.infrared_survey import check


class SliceResults(NamedTuple):
    calendar: windows.Calendar
    runs: np.ndarray
    outcomes: np.ndarray


def selections(v, compressed, record):
    """Recount all outcomes, independently intersecting the allowable date intervals."""
    require(digest(compressed) == record["archive"], "archive digest")
    raw = lzma.decompress(compressed)
    require(digest(raw) == record["raw"], "replay hash")
    data = json.loads(raw)
    require(set(data) == {"edges", "runs", "outcomes"} and canonical(data) == raw, "encoding")
    fields = record["result"]
    c = windows.calendar(v, independent=True)
    require(
        check.arrays(c.coverage, c.patterns, c.lengths) == fields["calendar"],
        "independent calendar",
    )
    count = len(c.patterns)
    require(
        count == fields["patterns"] and count * len(search.LEVELS) == len(data["edges"]), "grid"
    )
    require(2 * len(data["edges"]) == fields["fits"], "fit count")
    # Match the selected result's reshape view, including stride and ownership flags.
    runs = np.asarray(data["runs"], dtype=np.int64).reshape(count, len(search.LEVELS), 2)
    require(runs.tolist() == data["runs"] and check.arrays(runs) == fields["selected"], "runs")
    outcomes = search.tally(c, runs)
    require(outcomes.tolist() == data["outcomes"], "recounted outcomes")
    require(check.arrays(outcomes) == fields["outcomes"], "outcome hash")
    return SliceResults(c, runs, outcomes)


def read(*, git=False, full=False, refit=False):
    """Default mode checks digests and selections. Full mode also reconstructs detector state."""
    if full or refit:
        return verify.read(git=git, refit=refit)
    pinned = verify.publication()
    journal = (verify.EVIDENCE / "journal.jsonl").read_bytes()
    require(digest(journal) == pinned["journal"], "journal digest")
    head, reference, visits, rounds = verify.journal(journal, practice=False)
    require(head["host"]["revision"] == pinned["revision"], "source revision")
    verify.sources(head, git)
    v = study.load(False)
    require(study.identity(v) == head["input"], "photometry")
    archived = (verify.EVIDENCE / "stock.json.xz").read_bytes()
    require(digest(archived) == pinned["files"]["stock.json.xz"], "uploaded fits")
    result = selections(v, archived, reference)
    return dict(
        header=head,
        reference=reference,
        field=v,
        result=result,
        visits=visits,
        costs=verify.costs(rounds),
    )
