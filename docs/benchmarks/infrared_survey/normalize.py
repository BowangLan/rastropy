"""Freeze selected columns only. Instrument flags stay available to the timed application."""

import argparse
import csv
import hashlib
import io
import json
import lzma
from pathlib import Path

import numpy as np
from astropy.table import Table

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_survey import archive

FIELDS = "parent,mjd,dist,allwise,cc,quality,frame,qi,w1,e1,w2,e2"
LABELS = "hosts.csv"
SAMPLE = "exposures.csv.xz"
SUMMARY = "provenance.json"


def exposures(raw, table, targets):
    """Validate identifiers and positions. Preserve order-independent extraction fields."""
    expected = archive.count(raw, table)
    data = Table.read(io.BytesIO(raw), format="ascii.ipac")
    require(len(data) == expected, "unexpected IPAC row count")
    require(set(archive.TABLES[table][1]) <= set(data.colnames), "columns")
    allwise = table == "all"
    flags = ("cntr_mf",) if allwise else ("ph_qual", "qual_frame", "qi_fact")
    for col in ("mjd", "dist_x", "sample_01", "cntr_01", "cc_flags", "ra_01", "dec_01", *flags):
        require(np.ma.count_masked(data[col]) == 0, "missing required column")
    indices = np.array(data["cntr_01"], dtype=np.int64) - 1
    require(indices.min() >= 0 and indices.max() < len(targets), "position index")
    for col, key in (("ra_01", "RAJ2000"), ("dec_01", "DEJ2000"), ("sample_01", "ParentSamp")):
        expected_col = np.array([float(r[key]) for r in targets])[indices]
        require(np.all(np.abs(expected_col - data[col].data) < 1e-7), "wrong positions")
    require(np.all((data["dist_x"] >= 0) & (data["dist_x"] <= 2)), "cone")
    require(np.all((data["mjd"] > 55000) & (data["mjd"] < 61000)), "exposure date")
    suffix = "_ep" if allwise else ""
    values = []
    for b in ("w1", "w2"):
        for kind in ("mpro", "sigmpro"):
            v = np.ma.filled(data[b + kind + suffix], np.nan)
            require(not np.isinf(v).any(), "unbounded photometry")
            values.append(["" if np.isnan(x) else f"{x:.3f}" for x in v])
    if allwise:
        owners = list(map(int, data["cntr_mf"]))
        require(min(owners) > 0, "catalog key")
        quality = [("--", 0, 0.0)] * len(data)
    else:
        owners = [0] * len(data)
        quality = zip(data["ph_qual"], data["qual_frame"], data["qi_fact"], strict=True)
    records = []
    for parent, time, distance, owner, flags, (q, frame, qi), *m in zip(
        data["sample_01"],
        data["mjd"],
        data["dist_x"],
        owners,
        data["cc_flags"],
        quality,
        *values,
        strict=True,
    ):
        require(len(flags) == 4 and len(q) >= 2, "quality columns")
        records.append(
            (
                int(parent),
                f"{time:.8f}",
                f"{distance:.6f}",
                owner,
                str(flags[:2]),
                str(q[:2]),
                int(frame),
                float(qi),
                *m,
            )
        )
    return sorted(records)


def encode(rows):
    return "".join(",".join(map(str, row)) + "\n" for row in rows).encode("ascii")


def label_data(targets):
    f = io.StringIO(newline="")
    out = csv.DictWriter(f, archive.KEYS, lineterminator="\n")
    out.writeheader()
    out.writerows(targets)
    return f.getvalue().encode("utf-8")


def normalize(cache, folder):
    targets = archive.hosts((cache / "695.tsv").read_bytes())
    folder.mkdir(exist_ok=False, parents=True)
    (folder / LABELS).write_bytes(label_data(targets))
    summary = {"positions": len(targets), "labels": sha(folder / LABELS), "queries": []}
    with lzma.open(folder / SAMPLE, "xb", preset=6) as dest:
        dest.write((FIELDS + "\n").encode("ascii"))
        for table, filename, group in archive.batches(targets):
            records = exposures((cache / filename).read_bytes(), table, group)
            raw = encode(records)
            dest.write(raw)
            entry = dict(
                name=filename,
                positions=len(group),
                rows=len(records),
                matched=len({r[0] for r in records}),
                columns_sha256=hashlib.sha256(raw).hexdigest(),
            )
            summary["queries"].append(entry)
            print(filename, entry["rows"], entry["matched"], flush=True)
    summary["exposures"] = sum(e["rows"] for e in summary["queries"])
    summary["normalized_sha256"] = hashlib.sha256(
        lzma.decompress((folder / SAMPLE).read_bytes())
    ).hexdigest()
    (folder / SUMMARY).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print("Total positions and exposures", len(targets), summary["exposures"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    normalize(args.cache, args.folder)
