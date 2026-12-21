"""Reconstruct both reviews and separate the solver change from the Python change."""

import argparse
import json
from functools import partial
from pathlib import Path
from statistics import median

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import digest
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_cadence import study as calendar
from docs.benchmarks.record_checks import paired
from docs.benchmarks.wise_history import study as history
from docs.benchmarks.wise_history import verify as original
from docs.benchmarks.wise_prefixes import study
from examples import wise_history, wise_prefixes

REVISION = "64a38c480e573a067e15925a754838ec97853cf7"
RUN = 50856332823
RECORD = "c92a4ddf1518242ed210eb03356010ee7dda78ef1a06918048164632405ebbf2"
FILES = {"journal.jsonl", "edges.json.xz", "astropy.csv"}
# The primary question is what changing only the import buys in the batched script.
PAIRS = {
    "batch_solver": ("astropy_batch", "direct_batch"),
    "individual_solver": ("astropy", "direct"),
    "astropy_review": ("astropy", "astropy_batch"),
    "direct_review": ("direct", "direct_batch"),
    "combined": ("astropy", "direct_batch"),
}
STAGES = ("total", *history.STAGES)


def journal(raw, *, practice=False):
    def prepare(head):
        return partial(study.validate, previous_answer=study.check_head(head))

    return original.read_journal(
        raw, study, study.PRIMARY, prepare, REVISION, RUN, practice=practice
    )


def reconstruct(v, data, checks):
    """Rebuild individual and batched reviews from Astropy's ordered edge archive."""
    fits = original.decode(v, data, checks)
    wise_prefixes._check(v)
    for arm, compare in (
        ("astropy", wise_history.compare),
        ("astropy_batch", wise_prefixes.compare),
    ):
        original.check_review(v, fits, compare, data["astropy.csv"], checks[arm]["result"])


def costs(rounds):
    original.balance(rounds, study.ARMS)
    comparisons = {}
    for label, (a, b) in PAIRS.items():
        fields = a, a + "_repeat", b, b + "_repeat"
        values = comparisons[label] = {}
        for stage in STAGES:
            values[stage] = {}
            for clock in history.CLOCKS:
                k = clock if stage == "total" else stage + "_" + clock
                result = paired(rounds, study.SEED, fields, k)
                if result["decision"] == "Withheld":
                    result["ratio"] = None
                values[stage][clock] = result
    rss = {}
    for arm in study.ARMS:
        values = [r[arm]["kib"] for r in rounds]
        rss[arm] = dict(median=median(values) / 1024, peak=max(values) / 1024)
    return dict(comparisons=comparisons, rss=rss)


def read(folder=None, *, git=False):
    if folder is None:
        folder = study.HERE
        raw = (folder / "record.json").read_bytes()
        require(digest(raw) == RECORD, "publication index")
        # The new independent reference has the same bytes as the original study.
        # Only share the two identical answer files. Always read new timing records.
        answers = history.HERE / "evidence"
    else:
        raw = (folder / "origin.json").read_bytes()
        answers = folder
    entry = json.loads(raw)
    original.check_origin(entry, RUN, REVISION, "wise-prefixes", FILES)
    data = {}
    for filename, fingerprint in entry["files"].items():
        source = folder if filename == "journal.jsonl" else answers
        data[filename] = (source / filename).read_bytes()
        require(digest(data[filename]) == fingerprint, "archived " + filename)
    head, checks, visits, rounds = journal(data["journal.jsonl"])
    original.check_sources(head, study.sources(), REVISION, git)
    v = search.visits()
    require(head["input"] == calendar.identity(v), "paired visits")
    reconstruct(v, data, checks)
    require(calendar.identity(v) == head["input"], "unchanged observations")
    return dict(head=head, checks=checks, visits=visits, **costs(rounds))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--git", action="store_true")
    report = read(**vars(parser.parse_args()))
    print(len(report["visits"]), report["checks"]["astropy"]["result"])
    for label, values in report["comparisons"].items():
        print(label, values["total"]["cpu"])
