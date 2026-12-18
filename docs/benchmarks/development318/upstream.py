"""Record upstream WCSAxes test outcomes in an isolated interpreter."""

import hashlib
import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import data


class Observe:
    def __init__(self):
        self.outcomes = []
        self.warnings = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.outcomes.append((report.nodeid.split("/")[-1], report.when, report.outcome))

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        self.warnings.append(
            (
                nodeid.split("/")[-1],
                when,
                warning_message.category.__name__,
                str(warning_message.message),
            )
        )


def main():
    arm, output = sys.argv[1:]
    assert __debug__ and arm in ("stock", "scoped")
    data.conf.allow_internet = False
    active = arm == "scoped"
    if active:
        import rastropy as rt

    base = Path(astropy.__file__).parent
    root = base / "visualization/wcsaxes/tests"
    names = (
        "coordinate_helpers",
        "misc",
        "display_world_coordinates",
        "wcsapi",
        "grid_paths",
        "utils",
        "formatter_locator",
    )
    paths = [root / f"test_{name}.py" for name in names]
    observer = Observe()
    with (
        rt.capture_dispatch() if active else nullcontext({}) as calls,
        rt.accelerate_wcs_overlays() if active else nullcontext(),
    ):
        code = pytest.main(
            [
                "-q",
                "-p",
                "no:cacheprovider",
                "-c",
                "/dev/null",
                "--tb=short",
                "--confcutdir",
                str(base),
                *map(str, paths),
            ],
            plugins=[observer],
        )
    assert ("rastropy" in sys.modules) == active
    result = dict(
        outcomes=observer.outcomes,
        warnings=observer.warnings,
        sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        calls={"|".join(k): v for k, v in calls.items()},
    )
    Path(output).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
