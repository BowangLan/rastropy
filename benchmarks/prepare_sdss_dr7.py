"""Prepare observed SDSS DR7 redshifts; no network or performance measurement."""

import argparse
import gzip
import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np

EXPECTED_ROWS = 105783
MAX_COMPRESSED = 16 * 2**20
MAX_DECODED = 64 * 2**20
MAX_LINE = 16384


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def parse(path, expected_sha):
    """Match the pinned loader's column3/80-header-lines/float32 extraction."""
    before = stamp(path)
    if path.is_symlink() or not 0 < path.stat().st_size <= MAX_COMPRESSED:
        raise ValueError("catalog must be a bounded regular compressed file")
    if digest(path) != expected_sha:
        raise ValueError("compressed catalog SHA256 differs")
    values = bytearray()
    decoded_bytes, lines, headers = 0, 0, 0
    decoded_hash = hashlib.sha256()
    with gzip.open(path, "rb") as stream:
        while True:
            line = stream.readline(MAX_LINE + 1)
            if not line:
                break
            if len(line) > MAX_LINE:
                raise ValueError("catalog line exceeds bound")
            decoded_bytes += len(line)
            if decoded_bytes > MAX_DECODED:
                raise ValueError("decoded catalog exceeds bound")
            decoded_hash.update(line)
            lines += 1
            if headers < 80:
                headers += 1
                continue
            tokens = line.split(b"#", 1)[0].split()
            if not tokens:
                continue
            if len(tokens) <= 3:
                raise ValueError("catalog row lacks redshift column3")
            value = float(tokens[3])
            if not math.isfinite(value):
                raise ValueError("catalog contains nonfinite redshift")
            values.extend(struct.pack("<f", value))
            if len(values) // 4 > EXPECTED_ROWS:
                raise ValueError("catalog has more rows than pinned release")
    if headers != 80 or len(values) // 4 != EXPECTED_ROWS:
        raise ValueError("catalog header/row count differs from pinned release")
    if stamp(path) != before or digest(path) != expected_sha:
        raise ValueError("catalog changed while parsing")
    return np.frombuffer(values, dtype="<f4").copy(), dict(
        gzip_CRC_and_EOF_passed=True,
        decoded_bytes=decoded_bytes,
        decoded_sha256=decoded_hash.hexdigest(),
        total_lines=lines,
        header_lines=headers,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("fresh output directory required")
    z, integrity = parse(args.input, args.sha256)
    # Independent NumPy tokenization/conversion of the original compressed input.
    with gzip.open(args.input, "rb") as stream:
        reference = np.loadtxt(stream, skiprows=80, usecols=(3,), dtype="<f4")
    if not np.array_equal(z.view("<u4"), reference.view("<u4")):
        raise ValueError("independent pinned-loader redshift extraction differs")
    if digest(args.input) != args.sha256:
        raise ValueError("catalog changed during independent extraction")
    eligible = np.isfinite(z) & (z >= 0) & (z <= 4)
    indices = np.flatnonzero(eligible).astype("<u8")
    args.output.mkdir()
    arrays = {}
    for name, value in (
        ("all-redshifts-f32", z),
        ("selected-0-le-z-le-4-f32", z[eligible]),
        ("selected-original-row-indices-u64", indices),
    ):
        file = args.output / (name + ".npy")
        with file.open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        arrays[name] = dict(
            path=str(file),
            sha256=digest(file),
            bytes=file.stat().st_size,
            dtype=value.dtype.str,
            shape=list(value.shape),
        )
    result = dict(
        status="observed_catalog_two_independent_redshift_extractions_bitwise_equal",
        source=dict(path=str(args.input), sha256=args.sha256, bytes=args.input.stat().st_size),
        loader_commit="d7485a8acd8d01d927fc381e3a58653e6cd47865",
        loader_git_blob="3e250ca7c58b28e9f5375440b2aa7c21e05b4c84",
        extraction="80 header lines; zero-based column3; little-endian float32",
        original_rows=int(z.size),
        selected_rows=int(indices.size),
        above4=int(np.count_nonzero(z > 4)),
        below0=int(np.count_nonzero(z < 0)),
        nonfinite=int(np.count_nonzero(~np.isfinite(z))),
        min=float(z.min()),
        max=float(z.max()),
        median=float(np.median(z)),
        selection="isfinite(z) & (z>=0) & (z<=4), original order and indices retained",
        selected_case_is_adaptation=True,
        original_case_must_remain=True,
        arrays=arrays,
        integrity=integrity,
        performance_measured=False,
        project_or_population_votes=0,
        source_script_sha256=digest(Path(__file__)),
    )
    with (args.output / "result.json").open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
