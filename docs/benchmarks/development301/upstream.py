"""Run the installed Astropy convolution tests in two processes and compare per-test status."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy.convolution
import pytest

import rastropy


class Outcomes:
    def __init__(self):
        self.state = []

    def pytest_runtest_logreport(self, report):
        self.state.append(
            (
                report.nodeid.split("convolution/tests/")[-1],
                report.when,
                report.outcome,
                hasattr(report, "wasxfail"),
            )
        )


def run(arm, output):
    if arm not in ("stock", "scope") or not __debug__:
        raise ValueError(arm)
    root = Path(astropy.convolution.__file__).parent
    status = Outcomes()
    with (
        rastropy.capture_dispatch() as counts,
        rastropy.accelerate_gaussian_integration() if arm == "scope" else nullcontext(),
    ):
        result = pytest.main(
            [
                "-q",
                "--disable-warnings",
                "-c",
                "/dev/null",
                "--tb=short",
                "--confcutdir",
                str(root),
                str(root / "tests/test_discretize.py"),
                str(root / "tests/test_kernel_class.py"),
                str(root / "tests/test_convolve_kernels.py"),
            ],
            plugins=[status],
        )
    print(counts)
    assert bool(
        sum(
            n
            for (op, where, _), n in counts.items()
            if op.startswith("convolution.discretize_integrate_") and where == "rust"
        )
    ) == (arm == "scope")
    assert status.state
    output.write_text(json.dumps(sorted(status.state)))
    return result


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
