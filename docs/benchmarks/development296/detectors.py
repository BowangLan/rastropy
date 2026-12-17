"""Read verified Large Format Camera frames without unpacking arbitrary tar paths."""

import hashlib
import re
import sys
import tarfile
from pathlib import Path

ARCHIVE = "373cfadcbfa4172516c146c8d07b0485e77f73a7af02712d71fc775e33fce659"


def extract(source, out):
    with source.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("incorrect Palomar archive")
        f.seek(0)
        out.mkdir()
        with tarfile.open(fileobj=f, mode="r|bz2") as package:
            for entry in package:
                if not re.fullmatch(r"example-cryo-LFC/(darks/)?ccd\.\d{3}\.0\.fits", entry.name):
                    continue
                if not entry.isfile() or entry.size != 17179200:
                    raise ValueError(entry.name)
                target = out / entry.name.removeprefix("example-cryo-LFC/")
                target.parent.mkdir(exist_ok=True)
                with target.open("xb") as dst:
                    dst.write(package.extractfile(entry).read())
    if len(list(out.rglob("*.fits"))) != 24:
        raise ValueError("missing detector frames")


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
