"""Derive the selected FITS bytes from the archived source layout, without Table.write."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development345 import report as baseline
from docs.benchmarks.development346.measure import COPIES, SIZES


def digest(block, copies=1, header=None):
    h = hashlib.sha256()
    if header is not None:
        h.update(header)
    for _ in range(copies):
        h.update(block)
    if header is not None:
        h.update(bytes(-(len(block) * copies) % 2880))
    return h.hexdigest()


def derive(folder):
    prior = baseline.load()[0]
    expected = {}
    for tier, n in SIZES.items():
        source = folder / f"{tier}.fits"
        require(sha(source) == prior[tier]["info"]["source_fits"], "input hash")
        raw = source.read_bytes()
        header = raw[:5760]
        # Two FITS header blocks followed by packed 75-byte rows with the
        # fifth eight-byte field holding redshift. Do not consult the index.
        row_count = f"NAXIS2  = {n:20d}".encode("ascii")
        require(
            header.count(row_count) == 1 and b"NAXIS1  =                   75" in header, "shape"
        )
        groups = 5 if tier == "super" else 1
        redshift = np.ndarray((n // groups,), ">f8", raw, 5760 + 32, (75 * groups,))
        order = np.argsort(redshift, kind="stable")
        data = np.frombuffer(raw, "u1", count=n * 75, offset=5760)
        rows = data.reshape(-1, groups * 75)[order].reshape(n, 75)
        expected[tier] = digest(memoryview(rows).cast("B"), header=header)
        require(expected[tier] == prior[tier]["rounds"][0][0]["observed"]["fits"], "selection")
        if tier == "super":
            new = header.replace(row_count, f"NAXIS2  = {n * COPIES:20d}".encode("ascii"))
            offsets = [0, 8, 16, 24, 32, 40, 48, 56, 75]
            expected["stress"] = {
                "columns": [
                    digest(rows[:, i:j].tobytes(), COPIES) for i, j in zip(offsets, offsets[1:])
                ],
                "fits": digest(memoryview(rows).cast("B"), COPIES, new),
                "length": len(new) + ((n * 75 * COPIES + 2879) // 2880) * 2880,
            }
    return expected


if __name__ == "__main__":
    print(json.dumps(derive(Path(sys.argv[1])), indent=2))
