"""Run unmodified unit suites with and without the new scope in separate processes."""

import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest

import rastropy as rt

if __name__ == "__main__":
    (arm,) = sys.argv[1:]
    assert arm in ("stock", "scope")
    tests = Path(astropy.__file__).parent / "units/tests"
    with (
        rt.capture_dispatch() as counts,
        rt.accelerate_unit_parsing() if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            [
                "-q",
                "--tb=short",
                "--disable-warnings",
                "-c",
                "/dev/null",
                *(
                    str(tests / name)
                    for name in (
                        "test_format.py",
                        "test_aliases.py",
                        "test_units.py",
                        "test_structured.py",
                    )
                ),
            ]
        )
    print(counts)
    assert bool(sum(n for (_, route, _), n in counts.items() if route == "rust")) == (
        arm == "scope"
    )
    sys.exit(status)
