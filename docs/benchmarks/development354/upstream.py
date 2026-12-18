"""Run shipped Astropy and Matplotlib tests with reference images from the same revision."""

import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import astropy
import matplotlib
import numpy as np
import pytest
from astropy.visualization import ImageNormalize
from matplotlib.colors import Colormap


class Observer:
    def __init__(self):
        self.reports = []
        self.warnings = []
        self.deselected = 0

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.reports.append(
                (report.nodeid, report.when, report.outcome, hasattr(report, "wasxfail"))
            )

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        w = warning_message
        self.warnings.append((nodeid, when, w.category.__name__, str(w.message)))

    def pytest_deselected(self, items):
        self.deselected += len(items)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def run(role, folder, source):
    revision = "d3ca9172e392048ec242b90e8423e88d1a3000b2"

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=source).strip()

    assert git("rev-parse", "HEAD").decode() == revision
    assert not git("status", "--porcelain")
    tests = source / "lib/matplotlib/tests"
    assert role in ("stock", "current") and "rastropy" not in sys.modules
    folder.mkdir()
    os.chdir(folder)
    shutil.copytree(tests / "baseline_images/test_colors", "baseline_images/test_colors")
    sources = {}
    for name in ("conftest.py", "test_colors.py"):
        path = Path(matplotlib.__file__).parent / "tests" / name
        shutil.copyfile(path, name)
        sources[name] = digest(path.read_bytes())
        assert (
            digest(Path(name).read_bytes()) == sources[name] == digest((tests / name).read_bytes())
        )
    for name in ("test_norm.py", "test_stretch.py"):
        path = Path(astropy.__file__).parent / "visualization/tests" / name
        shutil.copyfile(path, name)
        sources[name] = digest(path.read_bytes())
        assert digest(Path(name).read_bytes()) == sources[name]
    original = ImageNormalize.__call__, Colormap.__call__
    context = nullcontext()
    audit = nullcontext({})
    if role == "current":
        import rastropy

        context = rastropy.accelerate_image_rendering()
        audit = rastropy.capture_dispatch()
    observer = Observer()
    np.random.seed(3542026)
    random.seed(3542026)
    with audit as hits, context:
        assert (Colormap.__call__ is original[1]) == (role == "stock")
        rc = pytest.main(
            [
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "test_norm.py",
                "test_stretch.py",
                "test_colors.py",
            ],
            plugins=[observer],
        )
    assert (ImageNormalize.__call__, Colormap.__call__) == original
    assert (role == "current") == ("rastropy" in sys.modules)
    # pytest discovers the checkout root and prefixes node IDs with
    # the different absolute or relative paths of the two scratch folders.
    Path("raw.json").write_text(json.dumps(observer.reports))
    cases = []
    for node, *details in observer.reports:
        name, sep, case = node.partition("::")
        assert sep and Path(name).name in sources
        cases.append([Path(name).name + sep + case, *details])
    data = dict(
        revision=revision,
        files=sources,
        png={
            p.as_posix(): digest(p.read_bytes())
            for p in sorted(Path("result_images").rglob("*.png"))
            if not p.is_symlink()
        },
        astropy=astropy.__version__,
        matplotlib=matplotlib.__version__,
        numpy=np.__version__,
        pytest=pytest.__version__,
        deselected=observer.deselected,
        returned=int(rc),
        counts=Counter(row[2] for row in observer.reports),
        notices=len(observer.warnings),
        cases=digest(json.dumps(cases).encode()),
        outcomes=cases,
        warnings=digest(json.dumps(observer.warnings).encode()),
        hits={"|".join(k): v for k, v in hits.items()},
    )
    Path("outcomes.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    assert not rc


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
