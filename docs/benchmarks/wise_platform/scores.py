"""Check ranking and find the exact binary64 cuts that can change the candidate list."""

import argparse
import csv
import io
import json
import struct
from itertools import pairwise

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.wise_platform import evidence, reconstruct
from examples import wise_visits

HERE = reconstruct.HERE
DIFFERENCES = "16ca2899b6d5d1e496a57b5783fd868868569132b59b11be042468f5be2d4c60"
VISITS = "25de9efaac228b89275b26c116f3a8ea968f331c34def7fd2d9c08743d9b2f2d"
SYSTEMS = {"x86": "x86312", "arm": "arm312", "apple": "apple312"}


def record(documents):
    require(sha(HERE / "differences.json") == DIFFERENCES, "photometry audit")
    differences = json.loads((HERE / "differences.json").read_bytes())
    inventory = reconstruct.programs()
    require(set(differences) == set(inventory) and len(inventory) == 3, "conversions")
    for key, item in inventory.items():
        q = differences[key]
        require(q["hosts"] == item["hosts"], "provenance")
        for host in q["hosts"]:
            label = host.replace("-3.", "3")
            check = documents[label]
            native = check["report"]["observations"]["native"]
            require(
                q["csv"] == native["result"]["file"]
                and q["observed"]["score"] == check["counts"]["native"],
                "archived results",
            )
    v = wise_visits.load(HERE / "visits.npz", VISITS)
    require(
        reconstruct.check.arrays(*v) == documents["arm312"]["report"]["table"]["visits"],
        "portable archive",
    )
    return differences


def bits(value):
    """Monotone integer index for a positive, finite binary64 score."""
    return struct.unpack(">Q", struct.pack(">d", value))[0]


def levels(documents):
    values = {}
    for sys, run in SYSTEMS.items():
        sha256 = documents[run]["report"]["observations"]["native"]["result"]["file"]
        raw = (evidence.ARCHIVE / (sha256 + ".csv")).read_bytes()
        require(evidence.digest(raw) == sha256, "candidate checksum")
        ids, scores = evidence.scores(raw)
        indices = [int(x["parent"]) for x in ids if x["date"]]
        for parent, score in zip(indices, scores.tolist(), strict=True):
            values.setdefault(parent, {})[sys] = score
    selected = sorted(values, key=lambda i: (-values[i]["x86"], i))
    out = []
    for rank, parent in enumerate(selected, 1):
        row = values[parent]
        require(set(row) == set(SYSTEMS), "identical candidate set")
        lo, hi = min(row.values()), max(row.values())
        out.append(
            dict(
                rank=rank,
                parent=parent,
                **row,
                low_excluded=lo,
                high_included=hi,
                binary64_cuts=bits(hi) - bits(lo),
            )
        )
    require(
        all(a["low_excluded"] > b["high_included"] for a, b in pairwise(out)),
        "overlapping score ranges",
    )
    return out


def report(documents):
    record(documents)
    rows = levels(documents)
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    doc = evidence.read()
    output = report(doc)
    path = HERE / "scores.csv"
    if cli.parse_args().check:
        require(output == path.read_bytes(), "stale score table")
    else:
        path.write_bytes(output)
    print(f"Verified {len(doc)} configurations, {len(output.splitlines()) - 1} ranked candidates")
