"""Run the installed Astropy unit tests in a fresh process per mode with network disabled."""

import hashlib
import json
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy import units as u
from astropy.utils import data, iers

from docs.benchmarks.development275.schedule import require


class Outcomes:
    def __init__(self):
        self.state = []

    def pytest_runtest_logreport(self, report):
        self.state.append(
            (
                report.nodeid.split("site-packages/")[-1],
                report.when,
                report.outcome,
                hasattr(report, "wasxfail"),
            )
        )


def bindings():
    return tuple(vars(u.Quantity)[k] for k in ("__new__", "__array_function__", "__iter__"))


def run(arm, output):
    require(arm in ("stock", "prior", "current") and __debug__, "mode or assertions")
    root = Path(astropy.__file__).parent / "units/tests"
    data.conf.allow_internet = iers.conf.auto_download = False
    before = bindings()
    record = Outcomes()
    api = None
    if arm != "stock":
        import rastropy as api
    with (
        api.capture_dispatch() if api else nullcontext() as calls,
        api.accelerate_quantities(scalars=arm == "current") if api else nullcontext(),
    ):
        require((bindings() != before) == bool(api), "activation")
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(root.parents[1]),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data and not hugemem",
                "--disable-warnings",
                "--tb=short",
                str(root),
            ],
            plugins=[record],
        )
    require(bindings() == before, "descriptor restoration")
    require(record.state and (api or "rastropy" not in sys.modules), "test or reference isolation")
    raw = json.dumps(sorted(record.state), separators=(",", ":")).encode() + b"\n"
    output.write_bytes(raw)
    print(
        json.dumps(
            dict(
                astropy=astropy.__version__,
                numpy=np.__version__,
                arm=arm,
                calls={"|".join(k): n for k, n in (calls or {}).items()},
                reports=Counter(f"{when} {outcome}" for _, when, outcome, _ in record.state),
                digest=hashlib.sha256(raw).hexdigest(),
            ),
            sort_keys=True,
        )
    )
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
