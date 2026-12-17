"""Run the unchanged five-way experiment worker against one installed wheel."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development297"))
from worker import canonical, execute  # noqa: E402

if __name__ == "__main__":
    task, arm, path, target, mode = sys.argv[1:]
    # "previous" selects the prior release of the serial ensemble scope.
    # Keep the original worker's raw arm and instrumented call counts.
    actual = "serial" if arm == "previous" else arm
    row = execute(task, actual, Path(path), mode == "gate")
    row["configuration"] = arm
    row["density_lanes"] = None
    if arm in ("serial", "parallel", "previous"):
        from rastropy import _native

        # Read this after the clocks stop. Pool admission, including
        # the system-exp probes, must be charged to each first scope.
        row["density_lanes"] = getattr(_native.LensWorkers(1), "density_lanes", 1)
    with Path(target).open("xb") as dest:
        dest.write(canonical(row))
