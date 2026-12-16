"""Run the public sensitivity tests installed alongside the pinned Gammapy wheel."""

from pathlib import Path

import gammapy
import pytest

import rastropy as r
from rastropy import _gammapy_sensitivity as scope


def main():
    base = Path(gammapy.__file__).parent / "estimators"
    cases = [
        str(base / "points/tests/test_sensitivity.py"),
        str(base / "tests/test_parameter_estimator.py")
        + "::test_parameter_sensitivity_estimator_negative_excess",
    ]
    with r.capture_dispatch() as log, r.accelerate_gammapy_sensitivity():
        assert scope.Selection.ts_asimov is not scope._TS
        # These five self-contained tests do not need the extra pytest header plugin.
        status = pytest.main(["--noconftest", "-p", "no:cacheprovider", "-q", *cases])
    assert scope.Selection.ts_asimov is scope._TS
    assert status == pytest.ExitCode.OK
    assert log[(scope._OP, "rust", "normalization")] == 0
    assert log[(scope._OP, "gammapy", "reference")] >= 101
    print("Reference evaluations", log[(scope._OP, "gammapy", "reference")])


if __name__ == "__main__":
    main()
