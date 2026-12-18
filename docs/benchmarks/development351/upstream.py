"""Run three installed Gammapy test modules and keep per-phase outcomes."""

import hashlib
import json
import os
import sys
import urllib.request
from contextlib import nullcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "https://raw.githubusercontent.com/gammapy/gammapy-data/ee0df6ec99ae854b4f6ced884574782103e0d7b5/"
TESTS = (
    "modeling/tests/test_fit.py",
    "modeling/tests/test_iminuit.py",
    "estimators/tests/test_parameter_estimator.py",
)


class Record:
    def __init__(self):
        self.episodes = []

    def pytest_runtest_logreport(self, report):
        self.episodes.append([report.nodeid.split("gammapy/")[-1], report.when, report.outcome])


def main(role, target=None):
    if role not in ("stock", "scoped", "fetch"):
        raise ValueError(role)
    folder = Path(os.environ["GAMMAPY_DATA"])
    for name, digest in json.loads((HERE / "fixtures.json").read_bytes()).items():
        path = folder / name
        if not path.exists() and role == "fetch":
            with urllib.request.urlopen(BASE + name, timeout=60) as handle:
                raw = handle.read()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(name)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    if role == "fetch":
        return
    import gammapy
    import pytest
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    plugin = Record()
    active = role == "scoped"
    if active:
        import rastropy as rt

    tests = [str(Path(gammapy.__file__).parent / name) for name in TESTS]
    with (
        rt.capture_dispatch() if active else nullcontext() as calls,
        rt.accelerate_gammapy_covariance(shared_model=True) if active else nullcontext(),
        rt.accelerate_gammapy_fits(minuit_batch=True) if active else nullcontext(),
    ):
        rc = pytest.main(
            ["-q", "-rs", "--tb=short", "-p", "no:cacheprovider", *tests], plugins=[plugin]
        )
    if rc:
        raise SystemExit(rc)
    print(calls)
    Path(target).write_text(json.dumps(plugin.episodes, indent=2) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
