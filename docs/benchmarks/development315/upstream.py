"""Bind installed Astropy test modules to either callback and compare per-case outcomes."""

import hashlib
import json
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

import astropy
import pytest
from astropy.convolution import convolve_fft

CASES = ("test_convolve_fft", "test_convolve_kernels", "test_convolve_nddata")


class Outcomes:
    def __init__(self):
        self.rows = []

    def pytest_runtest_logreport(self, report):
        self.rows.append(
            [
                report.nodeid.split("convolution/tests/")[-1],
                report.when,
                report.outcome,
                hasattr(report, "wasxfail"),
            ]
        )


def run(arm, dest):
    result = Outcomes()
    calls = {}
    modules = [import_module("astropy.convolution.tests." + name) for name in CASES]
    paths = [Path(m.__file__) for m in modules]
    with ExitStack() as stack:
        impl = convolve_fft
        if arm == "current":
            import rastropy

            calls = stack.enter_context(rastropy.capture_dispatch())
            impl = stack.enter_context(rastropy.reuse_fft_kernels())
        for mod in modules:
            stack.enter_context(patch.object(mod, "convolve_fft", impl))
        rc = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(paths[0].parent),
                "--tb=short",
                *map(str, paths),
            ],
            plugins=[result],
        )
    if rc or not result.rows or any(m.convolve_fft is not convolve_fft for m in modules):
        raise RuntimeError("installed suite failed or binding not restored")
    dest.write_text(
        json.dumps(
            dict(
                astropy=astropy.__version__,
                files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                results=sorted(result.rows),
                calls={"|".join(k): v for k, v in calls.items()},
            )
        )
    )


def compare(folder):
    docs = []
    for arm in ("stock", "current"):
        dest = folder / (arm + ".json")
        subprocess.run([sys.executable, "-B", __file__, arm, str(dest)], check=True)
        docs.append(json.loads(dest.read_bytes()))
    counts = [doc.pop("calls") for doc in docs]
    if docs[0] != docs[1] or counts[0] or not counts[1]:
        raise ValueError("upstream comparison")
    rows = docs[0].pop("results")
    cases = Counter(v[2] for v in rows if v[1] == "call")
    print(
        json.dumps(
            dict(
                **docs[0],
                counts=cases,
                phases=len(rows),
                outcomes=hashlib.sha256(
                    json.dumps(rows, separators=(",", ":")).encode()
                ).hexdigest(),
                dispatch=counts[1],
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        compare(Path(sys.argv[1]))
    else:
        run(sys.argv[1], Path(sys.argv[2]))
