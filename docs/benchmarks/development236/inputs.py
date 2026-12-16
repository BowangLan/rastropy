"""Verify the published LFC archive and unpack only its fourteen detector images."""

import hashlib
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "benchmark-results/inputs/lfc227"
DIGEST = "373cfadcbfa4172516c146c8d07b0485e77f73a7af02712d71fc775e33fce659"
NAMES = [f"ccd.{i:03}.0.fits" for i in (*range(1, 7), *range(14, 20), 37, 43)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(path):
    assert __debug__
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
            raise ValueError("unexpected Zenodo archive")
    seen = {}
    OUT.mkdir(exist_ok=True, parents=True)
    with tarfile.open(path, "r|bz2") as tar:
        for m in tar:
            name = Path(m.name).name
            if name not in NAMES or m.name != "example-cryo-LFC/" + name:
                continue
            assert name not in seen and m.isfile() and m.size == 17179200
            data = tar.extractfile(m).read()
            assert len(data) == m.size
            dest = OUT / name
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(data)
            assert data == dest.read_bytes()
            seen[name] = sha(data)
    assert sorted(seen) == NAMES
    result = dict(lfc=seen, archive=DIGEST)
    pin = HERE / "inputs.json"
    assert all(json.loads(pin.read_bytes())[k] == v for k, v in result.items())
    print(len(seen), "verified images")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
