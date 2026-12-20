"""Verify two DR9 originals and prepare uncompressed FITS row prefixes."""

import hashlib
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import require

BASE = "sweep-180p045-190p050"
FILES = (BASE + ".fits", BASE + "-pz.fits")
SHA = (
    "d14a979bc23ca5977c6f9181256453543a6f353ab55f5651113afc18ded181c4",
    "5dbe7c27f91c35a2b8ea9b0dfff27b94e24b18fcb7016553b7deb6d404adbfd0",
)
LAYOUT = ((17280, 40320, 449), (2880, 8640, 55))
SIZES = {"medium": 16_384, "large": 131_072, "super": 2_014_996}
TOTAL = SIZES["super"]


def checksum(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def prefix(path, dest, rows, layout):
    """The pinned tables have one fixed-width BINTABLE and no checksum cards."""
    start, offset, width = layout
    require(0 < rows < TOTAL, "use the original file for all rows")
    with path.open("rb") as file:
        header = bytearray(file.read(offset))
        require(len(header) == offset, "short header")
        require(header[start : start + 20] == b"XTENSION= 'BINTABLE'", "extension")
        require(not any(key in header for key in (b"CHECKSUM=", b"DATASUM =")), "checksum")
        begin = start + 4 * 80
        require(header[begin : begin + 30] == f"NAXIS2  = {TOTAL:20}".encode(), "rows")
        require(header[begin - 80 : begin - 50] == f"NAXIS1  = {width:20}".encode(), "width")
        header[begin + 10 : begin + 30] = f"{rows:20}".encode()
        with dest.open("xb") as out:
            out.write(header)
            left = width * rows
            while left:
                block = file.read(min(left, 2**20))
                require(block, "short rows")
                out.write(block)
                left -= len(block)
            out.write(bytes((-width * rows) % 2880))


def stage(source, out):
    for name, sha in zip(FILES, SHA, strict=True):
        require(checksum(source / name) == sha, f"unexpected archive {name}")
    out.mkdir(exist_ok=False)
    for tier, rows in SIZES.items():
        folder = out / tier
        folder.mkdir()
        for name, layout in zip(FILES, LAYOUT, strict=True):
            src = source / name
            dst = folder / name
            if rows == TOTAL:
                dst.symlink_to(src.resolve(strict=True))
            else:
                prefix(src, dst, rows, layout)
            print(tier, name, dst.stat().st_size, checksum(dst))


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
