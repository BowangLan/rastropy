"""Exercise the installed Specutils tests without changing their inputs."""

import argparse
from contextlib import nullcontext
from pathlib import Path

import pytest
import specutils

import rastropy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("stock", "scoped"))
    args = parser.parse_args()
    tests = Path(specutils.__file__).parent / "tests"
    names = ("test_continuum.py", "test_fitting.py")
    paths = [str(tests / name) for name in names]
    scope = rastropy.accelerate_polynomial_fits() if args.mode == "scoped" else nullcontext()
    with scope as s:
        code = pytest.main(["-q", "-ra", "--tb=short", "-m", "not remote_data", *paths])
    if s is not None:
        print(f"Native Jacobians {s.matrices}, delegated {s.fallbacks}, restored {s.restored}")
        if not s.restored:
            raise RuntimeError("fitter was not restored")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
