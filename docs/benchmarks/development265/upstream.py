"""Run installed upstream tests in a fresh process and record audit counts."""

import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest

import rastropy as r


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", choices=["astropy", "gammapy"])
    parser.add_argument("backend", choices=["original", "reuse"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.package == "astropy":
        import astropy.units as module
    else:
        import gammapy.astro.source as module
    folder = Path(module.__file__).parent / "tests"
    args.directory.mkdir(exist_ok=True, parents=True)
    stem = args.directory / f"{args.package}-{args.backend}"
    ctx = r.reuse_unit_systems() if args.backend == "reuse" else nullcontext()
    with ctx as audit:
        status = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "--disable-warnings",
                "--confcutdir=" + str(folder.parents[1] if args.package == "astropy" else folder),
                "--junitxml=" + str(stem.with_suffix(".xml")),
                str(folder),
            ]
        )
    record = {
        "package": args.package,
        "backend": args.backend,
        "status": int(status),
        "audit": audit.snapshot() if audit else None,
    }
    print(json.dumps(record), flush=True)
    stem.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n")
    sys.exit(status)


if __name__ == "__main__":
    main()
