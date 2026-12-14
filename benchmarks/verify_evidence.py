"""Verify a published evidence archive without importing scientific packages.

The caller supplies trusted archive and index digests. This checks stored bytes
and inventory, not the numerical correctness of the evidence or its producer.
No archive member is extracted or executed. Origin checks are optional because
the original absolute build/cache paths need not exist on another machine.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _digest(path: Path) -> str:
    _require(path.is_file() and not path.is_symlink(), f"regular file required: {path}")
    before = path.stat()
    with path.open("rb") as stream:
        result = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.stat()
    _require(
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns),
        f"file changed during verification: {path}",
    )
    return result


def verify(
    bundle: Path,
    archive_sha256: str,
    index_sha256: str,
    *,
    check_origins: bool = False,
    max_decoded_bytes: int = 1024**3,
) -> dict:
    """Read the complete indexed file inventory and stream payload hashes.

    The byte limit covers indexed file contents, excluding tar/gzip metadata.
    This is a verifier for trusted digest pins, not an untrusted archive parser.
    """
    _require(bool(_SHA256.fullmatch(archive_sha256)), "invalid trusted archive digest")
    _require(bool(_SHA256.fullmatch(index_sha256)), "invalid trusted index digest")
    _require(max_decoded_bytes > 0, "decoded-byte limit must be positive")
    archive = bundle / "evidence.tar.gz"
    index = bundle / "source-index.json"
    _require(index.stat().st_size <= 16 * 1024**2, "index exceeds 16 MiB")
    _require(_digest(index) == index_sha256, "index digest differs")
    _require(_digest(archive) == archive_sha256, "archive digest differs")
    inventory = json.loads(index.read_bytes())["members"]
    expected = {}
    total = 0
    for row in inventory:
        name = row["path"]
        _require(isinstance(name, str) and bool(name), "nonempty member name required")
        path = PurePosixPath(name)
        _require(
            bool(path.parts)
            and not path.is_absolute()
            and ".." not in path.parts
            and str(path) == name,
            f"noncanonical member path: {name}",
        )
        _require(name not in expected, f"duplicate index member: {name}")
        _require(type(row["bytes"]) is int and row["bytes"] >= 0, "invalid member size")
        _require(bool(_SHA256.fullmatch(row["sha256"])), "invalid member digest")
        total += row["bytes"]
        _require(total <= max_decoded_bytes, "indexed payload exceeds decoded-byte limit")
        expected[name] = row
    seen = set()
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            _require(member.isfile(), f"nonregular archive member: {member.name}")
            _require(member.name not in seen, f"duplicate archive member: {member.name}")
            _require(member.name in expected, f"unindexed archive member: {member.name}")
            row = expected[member.name]
            _require(member.size == row["bytes"], f"member size differs: {member.name}")
            with stream.extractfile(member) as payload:
                actual = hashlib.file_digest(payload, "sha256").hexdigest()
            _require(actual == row["sha256"], f"member digest differs: {member.name}")
            if check_origins:
                origin = Path(row["origin"])
                _require(_digest(origin) == row["sha256"], f"origin digest differs: {origin}")
                _require(origin.stat().st_size == row["bytes"], f"origin size differs: {origin}")
            seen.add(member.name)
    _require(seen == set(expected), "indexed members missing from archive")
    _require(_digest(index) == index_sha256, "index changed during verification")
    _require(_digest(archive) == archive_sha256, "archive changed during verification")
    return {
        "schema": 1,
        "verified_members": len(seen),
        "decoded_payload_bytes": total,
        "archive_sha256": archive_sha256,
        "index_sha256": index_sha256,
        "current_origins_checked": check_origins,
        "verification_scope": "stored bytes and inventory; no scientific execution or parity proof",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--check-origins", action="store_true")
    parser.add_argument(
        "--max-decoded-mib", type=int, default=1024, help="indexed payload MiB; excludes metadata"
    )
    parser.add_argument("--output", type=Path, help="optional fresh JSON proof path")
    args = parser.parse_args()
    result = verify(
        args.bundle,
        args.archive_sha256,
        args.index_sha256,
        check_origins=args.check_origins,
        max_decoded_bytes=args.max_decoded_mib * 1024**2,
    )
    encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output is not None:
        with args.output.open("x") as stream:
            stream.write(encoded)
    print(encoded, end="")


if __name__ == "__main__":
    main()
