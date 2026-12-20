"""Build the label-free FITS input once, outside any timed region."""

import argparse
import csv
import hashlib
import json
import lzma
from pathlib import Path

import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_survey import archive, normalize
from examples.infrared_search import FIELDS, read


def labels(folder):
    with (folder / normalize.LABELS).open(encoding="utf-8", newline="") as f:
        source = csv.DictReader(f)
        require(source.fieldnames == archive.KEYS, "columns")
        entries = list(source)
    names = [int(r["ParentSamp"]) for r in entries]
    require(names == sorted(set(names)) and len(names) == archive.TOTAL, "host list")
    return entries


def rows(line):
    cells = line.rstrip(b"\n").split(b",")
    require(len(cells) == len(FIELDS), "exposure width")
    require(all(cells[:8]), "required exposure field")
    return tuple(v if v else np.nan for v in cells)


def source(folder):
    ids = labels(folder)
    meta = json.loads((folder / normalize.SUMMARY).read_bytes())
    require(
        meta["labels"] == sha(folder / normalize.LABELS) and meta["positions"] == len(ids), "hosts"
    )
    parents = np.asarray([int(t["ParentSamp"]) for t in ids], dtype=np.int64)
    raw = lzma.decompress((folder / normalize.SAMPLE).read_bytes())
    require(hashlib.sha256(raw).hexdigest() == meta["normalized_sha256"], "exposures")
    lines = iter(raw.splitlines(keepends=True))
    require(next(lines) == (normalize.FIELDS + "\n").encode(), "exposure columns")
    table = np.empty(meta["exposures"], dtype=FIELDS)
    pos = 0
    for (_, name, group), batch in zip(archive.batches(ids), meta["queries"], strict=True):
        require(batch["name"] == name and batch["positions"] == len(group), "batch order")
        end = pos + batch["rows"]
        require(pos < end <= len(table), "batch size")
        values = [next(lines) for _ in range(end - pos)]
        require(hashlib.sha256(b"".join(values)).hexdigest() == batch["columns_sha256"], name)
        table[pos:end] = np.fromiter(map(rows, values), dtype=FIELDS, count=end - pos)
        present = set(map(int, table["parent"][pos:end]))
        require(
            present <= {int(h["ParentSamp"]) for h in group} and len(present) == batch["matched"],
            "IDs",
        )
        pos = end
    require(pos == len(table) and next(lines, None) is None, "exposure count")
    return parents, table


def build(path, parents, table):
    """No catalog event dates, source names or classifications in the input."""
    hdu = fits.BinTableHDU(data=table, name="EXPOSURES")
    hdus = fits.HDUList([fits.PrimaryHDU(parents), hdu])
    hdus.writeto(path, overwrite=False)
    ids, rows = read(path)
    require(np.array_equal(ids, parents), "parent IDs")
    require(
        rows.dtype == table.dtype == FIELDS and rows.tobytes() == table.tobytes(), "exposure bytes"
    )
    return sha(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fits", type=Path)
    parser.add_argument("--folder", type=Path, default=archive.HERE)
    args = parser.parse_args()
    parents, table = source(args.folder)
    print(args.fits, len(parents), len(table), build(args.fits, parents, table))


if __name__ == "__main__":
    main()
