"""Run the installed, unmodified Astropy BLS tests in a fresh process per mode."""

import argparse
import contextlib
import hashlib
import json
from pathlib import Path

import astropy
import pytest
from astropy.timeseries.periodograms.bls import methods


class Report:
    def __init__(self):
        self.outcomes = {}

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            assert report.nodeid not in self.outcomes
            self.outcomes[report.nodeid] = report.outcome


def run(candidate):
    path = Path(astropy.__file__).parent / "timeseries/periodograms/bls/tests/test_bls.py"
    before = methods.bls_impl
    record = Report()
    data = dict(version=astropy.__version__, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    assert data["version"] == "7.2.4"
    with contextlib.ExitStack() as stack:
        if candidate:
            import rastropy
            from rastropy import _native

            data["native_sha256"] = hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest()
            log = stack.enter_context(rastropy.capture_dispatch())
            scope = stack.enter_context(rastropy.accelerate_transit_search(workers=1))
        status = pytest.main(
            [
                str(path),
                "--confcutdir",
                str(path.parent),
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
            ],
            plugins=[record],
        )
    assert methods.bls_impl is before
    assert data["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    if candidate:
        data["dispatch"] = [[*key, value] for key, value in sorted(log.items())]
        data["scope"] = dict(
            accepted=scope.accepted, declined=scope.declined, restored=scope.restored
        )
        assert scope.accepted and scope.restored
    data["outcomes"] = record.outcomes
    assert status == 0 and set(record.outcomes.values()) == {"passed"}
    return data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidate", action="store_true")
    args = parser.parse_args()
    with args.output.open("x") as file:
        json.dump(run(args.candidate), file, indent=2)
        file.write("\n")
