"""Validate and summarize the raw records produced by measure.sh."""

import argparse
import json
from pathlib import Path

from analysis import read, report
from run import BLOCKS, canonical
from verify import protocol, records

from docs.benchmarks.development275.schedule import require


def load(folder):
    files = set(folder.glob("*.json"))
    require(files and files <= {folder / f"{t}.json" for t in BLOCKS}, "expected raw records")
    docs = {}
    for tier in BLOCKS:
        path = folder / f"{tier}.json"
        if path not in files:
            continue
        raw = path.read_bytes()
        doc = json.loads(raw)
        require(raw == canonical(doc) + b"\n", "expected a raw worker record")
        # Match a whole source cohort, even when replaying at a later commit.
        prefix = "" if doc["sources"] == read("guide")["sources"] else "initial-"
        protocol(tier, doc, prefix)
        records(tier, doc, fresh=True)
        if tier != "guide":
            require(doc["gate"] == read(tier, prefix)["gate"], "detector observations changed")
        docs[tier] = doc
    require(len({doc["host"]["revision"] for doc in docs.values()}) == 1, "mixed revisions")
    require(len({canonical(doc["sources"]) for doc in docs.values()}) == 1, "mixed sources")
    return docs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "records", type=Path, help="Directory containing one or more raw tier files"
    )
    args = parser.parse_args()
    try:
        report(local=load(args.records))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(f"cannot summarize measurements ({error})")
