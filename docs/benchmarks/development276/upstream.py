"""Run all installed Astropy Table, NDData and metadata tests under one scope."""

import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import data, iers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stock", "scope"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    if args.mode == "scope":
        import rastropy

        manager = rastropy.accelerate_metadata_copies()
    else:
        manager = nullcontext()
    root = Path(astropy.__file__).resolve().parent
    tests = [str(root / k / "tests") for k in ("table", "nddata", "utils/metadata")]
    output = args.folder / args.mode
    with manager as scope:
        status = pytest.main(
            [
                "-q",
                "--tb=short",
                "--disable-warnings",
                "-p",
                "no:cacheprovider",
                f"--confcutdir={root}",
                f"--junitxml={output}.xml",
                *tests,
            ]
        )
    record = dict(
        mode=args.mode,
        version=astropy.__version__,
        status=int(status),
        audit=scope.snapshot() if scope else None,
    )
    output.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record))
    sys.exit(status)


if __name__ == "__main__":
    main()
