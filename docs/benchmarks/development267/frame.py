"""Read only the selected detector member after verifying the full Zenodo archive."""

import argparse
import hashlib
import tarfile
from pathlib import Path

ARCHIVE = "373cfadcbfa4172516c146c8d07b0485e77f73a7af02712d71fc775e33fce659"
FRAME = "d0322c84eeecb7f35485d0ef36b0cb87f2c2db5423bcec67f44f6d43048a41ab"
MEMBER = "example-cryo-LFC/ccd.043.0.fits"


def extract(source, dest):
    with source.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("incorrect LFC archive hash")
        f.seek(0)
        with tarfile.open(fileobj=f, mode="r|bz2") as package:
            for entry in package:
                if entry.name != MEMBER:
                    continue
                if not entry.isfile() or entry.size != 17179200:
                    raise ValueError("unexpected Palomar detector file")
                raw = package.extractfile(entry).read()
                if hashlib.sha256(raw).hexdigest() != FRAME:
                    raise ValueError("incorrect LFC image hash")
                with dest.open("xb") as output:
                    output.write(raw)
                return
    raise ValueError("LFC image missing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("frame", type=Path)
    args = parser.parse_args()
    extract(args.archive, args.frame)
