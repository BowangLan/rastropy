"""Run Astropy's own interval and image normalization test modules in a fresh process."""

import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.visualization import AsymmetricPercentileInterval as Interval


def main(mode):
    root = Path(astropy.__file__).parent / "visualization/tests"
    tests = [str(root / name) for name in ("test_interval.py", "test_norm.py")]
    before = Interval.get_limits
    if mode == "scope":
        import rastropy

        context = rastropy.accelerate_image_limits()
    elif mode == "stock":
        context = nullcontext()
    else:
        raise ValueError(mode)
    with context:
        if (Interval.get_limits is not before) != (mode == "scope"):
            raise RuntimeError("unexpected interval binding")
        status = pytest.main(["-q", "--tb=short", *tests])
    if Interval.get_limits is not before:
        raise RuntimeError("interval binding leaked")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
