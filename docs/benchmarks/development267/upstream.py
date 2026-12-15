"""Run the installed CCDProc test modules that call the spatial filters."""

import argparse
from contextlib import nullcontext
from pathlib import Path

import ccdproc
import numpy as np
import pytest

import rastropy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("stock", "scoped"))
    args = parser.parse_args()
    tests = Path(ccdproc.__file__).parent / "tests"
    paths = [
        str(tests / f"test_{name}.py")
        for name in ("ccdproc", "cosmicray", "wrapped_external_funcs")
    ]
    np.random.seed(20261210)
    with rastropy.accelerate_ccdproc() if args.mode == "scoped" else nullcontext() as scope:
        result = pytest.main(["-q", "-ra", "--tb=short", "-m", "not remote_data", *paths])
    if scope:
        print(f"Native spatial medians {scope.spatial_medians}, restored {scope.restored}")
        if not scope.restored or scope.spatial_medians == 0:
            raise RuntimeError("Expected CCDProc native routing and restoration")
    raise SystemExit(result)


if __name__ == "__main__":
    main()
