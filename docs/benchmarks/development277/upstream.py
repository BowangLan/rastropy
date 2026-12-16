"""Compare installed Astropy time tests, including outcomes and emitted warnings."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


class Outcomes:
    def __init__(self):
        self.results = {}
        self.warnings = []
        self.deselected = []

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        if report.when == "setup":
            if node in self.results:
                raise ValueError(f"duplicate node {node}")
            self.results[node] = []
        reason = getattr(report, "wasxfail", None)
        if report.skipped and isinstance(report.longrepr, tuple):
            reason = report.longrepr[2]
        self.results[node].append((report.when, report.outcome, reason))

    def pytest_warning_recorded(self, warning_message, when, nodeid):
        category = warning_message.category
        self.warnings.append(
            (nodeid, when, category.__module__, category.__qualname__, str(warning_message.message))
        )

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)


def worker(mode, dest):
    import astropy
    import pytest
    from astropy.utils import data, iers
    from run import bindings

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    root = Path(astropy.__file__).resolve().parent
    plugin = Outcomes()
    before = bindings()
    with ExitStack() as stack:
        counts = {}
        if mode == "scope":
            import rastropy

            counts = stack.enter_context(rastropy.capture_dispatch())
            stack.enter_context(rastropy.accelerate_time_scales())
        status = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                f"--confcutdir={root}",
                str(root / "time/tests"),
            ],
            plugins=[plugin],
        )
    if before != bindings() or ("rastropy" in sys.modules) != (mode == "scope"):
        raise ValueError("worker isolation or scope restoration")
    if status != pytest.ExitCode.OK:
        raise SystemExit(status)
    report = dict(
        version=astropy.__version__,
        results=plugin.results,
        deselected=plugin.deselected,
        warnings=plugin.warnings,
        calls=sorted([*key, count] for key, count in counts.items()),
    )
    dest.write_text(json.dumps(report, indent=2) + "\n")


def compare(folder):
    import difflib

    a, b = [json.loads((folder / f"{mode}.json").read_bytes()) for mode in ("stock", "scope")]
    if a["version"] != "7.2.4" or not a["results"] or a.pop("calls"):
        raise ValueError("unexpected reference")
    calls = b.pop("calls")
    if not any(c[1] == "rust" and c[3] > 0 for c in calls):
        raise ValueError("no native calls")
    if a != b:
        x, y = [json.dumps(r, sort_keys=True, indent=2).splitlines() for r in (a, b)]
        raise ValueError("\n".join(list(difflib.unified_diff(x, y, "stock", "scope"))[:100]))
    totals = Counter()
    for node, phases in a["results"].items():
        if [p[0] for p in phases] not in (["setup", "call", "teardown"], ["setup", "teardown"]):
            raise ValueError(f"unexpected phase sequence for {node}")
        if any(p[1] == "skipped" for p in phases):
            totals["skipped_or_xfailed"] += 1
        elif len(phases) == 3 and all(p[1] == "passed" for p in phases):
            totals["xpassed" if phases[1][2] is not None else "passed"] += 1
        else:
            raise ValueError(f"unexpected outcome for {node}")
    return dict(
        version=a["version"],
        cases=len(a["results"]),
        totals=totals,
        deselected=len(a["deselected"]),
        warnings=len(a["warnings"]),
        observations_sha256=fingerprint(a),
        calls=calls,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker", choices=("stock", "scope"))
    p.add_argument("--save", type=Path)
    args = p.parse_args()
    if args.worker:
        return worker(args.worker, args.save)
    env = dict(os.environ, PYTHONHASHSEED="0", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    with TemporaryDirectory() as temp:
        folder = args.save or Path(temp)
        folder.mkdir(exist_ok=True)
        for mode in ("stock", "scope"):
            path = folder / f"{mode}.json"
            cmd = [sys.executable, "-B", __file__, "--worker", mode, "--save", str(path)]
            subprocess.run(cmd, check=True, env=env)
        print("Time comparisons", json.dumps(compare(folder), sort_keys=True))


if __name__ == "__main__":
    main()
