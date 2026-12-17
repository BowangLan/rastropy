"""Run the installed spectral-cube tests in two processes and compare per-test status."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest
import spectral_cube

import rastropy


class Outcomes:
    def __init__(self):
        self.state = []

    def pytest_runtest_logreport(self, report):
        self.state.append(
            (
                report.nodeid.split("spectral_cube/tests/")[-1],
                report.when,
                report.outcome,
                hasattr(report, "wasxfail"),
            )
        )


def run(arm, output):
    if arm not in ("stock", "scope") or not __debug__:
        raise ValueError(arm)
    root = Path(spectral_cube.__file__).parent
    status = Outcomes()
    with (
        rastropy.capture_dispatch() as counts,
        rastropy.accelerate_spectral_cube() if arm == "scope" else nullcontext(),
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
                str(root / "tests/test_moments.py"),
                str(root / "tests/test_masks.py"),
                str(root / "tests/test_projection.py"),
            ],
            plugins=[status],
        )
    print(counts)
    assert bool(
        sum(
            n
            for (op, where, _), n in counts.items()
            if op.startswith("spectral_cube.") and where == "rust"
        )
    ) == (arm == "scope")
    assert status.state
    output.write_text(json.dumps(sorted(status.state)))
    return result


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
