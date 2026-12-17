"""Rebuild the observed decimal column from the NANOGrav 15-year timing release."""

import gzip
import hashlib
import re
import sys
import tarfile
from collections import Counter
from pathlib import Path

ARCHIVE = "15c029824cea837ae1da19fb5b553274cf9e745e90a9af166b2f44c22cd5f77a"
LEAPS = {53735, 54831, 56108, 57203, 57753}


def extract(path, output):
    with path.open("rb") as source:
        assert hashlib.file_digest(source, "sha256").hexdigest() == ARCHIVE
    counts = Counter()
    files = set()
    with (
        tarfile.open(path, "r|gz") as tar,
        output.open("xb") as target,
        gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0, compresslevel=6) as column,
    ):
        for member in tar:
            if not re.fullmatch(
                r"NANOGrav_15yr_v1\.0\.1/narrowband/tim/[^/]+\.nb\.tim", member.name
            ):
                continue
            assert member.isfile() and member.name not in files
            files.add(member.name)
            for row in tar.extractfile(member):
                fields = row.split(None, 5)
                if not fields or fields[0] in (b"C", b"FORMAT"):
                    continue
                assert len(fields) == 6 and re.fullmatch(rb"\d{5}\.\d{16}", fields[2]), row[:100]
                day = int(fields[2][:5])
                assert 53000 <= day <= 59200, day
                if day in LEAPS:
                    counts["leap"] += 1
                    continue
                counts["kept"] += 1
                column.write(fields[2] + b"\n")
    print(len(files), counts)
    with gzip.open(output, "rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest())


if __name__ == "__main__":
    extract(*map(Path, sys.argv[1:]))
