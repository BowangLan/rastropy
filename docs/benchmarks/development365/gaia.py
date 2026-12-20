"""Read only the byte ranges needed for six Gaia DR3 columns from STScI's HATS files."""

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest

BASE = "https://stpubdata.s3.amazonaws.com/gaia/gaia_dr3/public/hats/gaia/dataset/Norder=2/Dir=0"
COLUMNS = ("source_id", "ref_epoch", "ra", "dec", "pmra", "pmdec")
PARTS = (0, 1, 2, 3, 8, 16)
HERE = Path(__file__).resolve().parent


MANIFEST = {
    int(k): v
    for line in (HERE / "input.jsonl").read_bytes().splitlines()
    for k, v in json.loads(line).items()
}


def get(source, span, limit, path):
    req = [
        "curl",
        "--fail",
        "--silent",
        "--show-error",
        "--proto",
        "=https",
        "--connect-timeout",
        "20",
        "--max-time",
        "180",
        "--retry",
        "3",
        "--range",
        span,
        "--max-filesize",
        str(limit),
        "--dump-header",
        "-",
        "-o",
        str(path),
        source,
    ]
    hdr = subprocess.check_output(req).decode("latin-1")
    ranges = re.findall(r"(?i)content-range: bytes (\d+)-(\d+)/(\d+)", hdr)
    require(ranges, "server did not return partial content")
    lo, hi, size = map(int, ranges[-1])
    require(hi - lo + 1 == path.stat().st_size <= limit and hi < size, "range size")
    return lo, hi + 1, size


def ranges(metadata):
    require(metadata.num_columns == 153 and metadata.num_rows <= 2_000_000, "catalog")
    require([metadata.schema.names[i] for i in (3, 5, 6, 8, 14, 16)] == list(COLUMNS), "layout")
    for i in range(metadata.num_row_groups):
        group = metadata.row_group(i)
        for a, b in ((3, 8), (14, 16)):
            start, end = group.column(a), group.column(b)
            lo = start.dictionary_page_offset
            hi = end.dictionary_page_offset + end.total_compressed_size
            require(4 <= lo < hi and hi - lo <= 32 << 20, "chunk extent")
            yield lo, hi


def fetch(folder, k):
    source = f"{BASE}/Npix={k}.parquet"
    folder.mkdir(exist_ok=True, parents=True)
    f = folder / f"gaia-{k}.partial"
    path = folder / f"gaia-{k}.parquet"
    spans = MANIFEST[k]["spans"]
    size = spans[-1][1]
    if not path.exists():
        # This local sparse cache can only be used to read COLUMNS.
        sparse = f.with_suffix(".sparse")
        with sparse.open("wb") as out:
            out.write(b"PAR1")
            for lo, hi, h in spans:
                require(4 <= lo < hi <= size and hi - lo <= 32 << 20, "requested span")
                actual = get(source, f"{lo}-{hi - 1}", hi - lo, f)
                require(actual == (lo, hi, size), "returned byte range")
                raw = f.read_bytes()
                require(digest(raw) == h, f"source range {k} {lo}")
                out.seek(lo)
                out.write(raw)
        sparse.replace(path)
        f.unlink()
    require(path.stat().st_size == size, "source file size")
    with path.open("rb") as stream:
        require(stream.read(4) == b"PAR1", "magic")
        for lo, hi, h in spans:
            stream.seek(lo)
            require(digest(stream.read(hi - lo)) == h, f"cached range {k} {lo}")
    return path


def read(path):
    meta = pq.read_metadata(path)
    hasher = []
    with path.open("rb") as stream:
        end = path.stat().st_size
        start = end - meta.serialized_size - 8
        for a, b in [*ranges(meta), (start, end)]:
            stream.seek(a)
            hasher.append([a, b, digest(stream.read(b - a))])
    tbl = pq.read_table(path, columns=list(COLUMNS), use_threads=False)
    source, epoch, *data = (tbl[k].to_numpy() for k in COLUMNS)
    require(source.dtype == np.int64 and np.unique(source).size == len(source), "IDs")
    require(np.all(epoch == 2016.0) and all(a.dtype == float for a in data), "type and epoch")
    valid = np.isfinite(np.stack(data)).all(axis=0)
    values = [source[valid], *(a[valid] for a in data)]
    info = dict(
        spans=hasher, rows=len(source), finite=int(valid.sum()), values=list(map(digest, values))
    )
    return values, info


def verified(folder, k):
    require(k in PARTS and tuple(MANIFEST) == PARTS, "source tiles")
    path = fetch(folder, k)
    values, info = read(path)
    require(info == MANIFEST[k], f"input {k}")
    return values, info


def run(folder, parts):
    for k in parts:
        _, info = verified(folder, k)
        print(canonical({str(k): info}).decode(), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), list(map(int, sys.argv[2:])) or PARTS)
