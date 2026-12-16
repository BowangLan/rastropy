"""Offline public test replay using installed, unchanged sources in fresh processes."""

import json
import random
import sys
from pathlib import Path

import astropy
import hypothesis
import numpy as np
import pytest
import reproject
from astropy.utils.data import conf

from docs.benchmarks.development285.upstream import Outcome, sha


def run(filename):
    files = {}
    checks = {}
    for package, modules in (
        (
            astropy,
            (
                "wcs/tests/test_utils",
                "wcs/wcsapi/tests/test_fitswcs",
                "wcs/wcsapi/tests/test_high_level_api",
            ),
        ),
        (
            reproject,
            (
                "interpolation/tests/test_core",
                "mosaicking/tests/test_coadd",
                "mosaicking/tests/test_wcs_helpers",
            ),
        ),
    ):
        for name in modules:
            path = Path(package.__file__).parent / (name + ".py")
            files[str(path)] = path
            checks[f"{package.__name__}/{name}.py"] = sha(path.read_bytes())
    import rastropy

    ctx = rastropy.accelerate_pixel_mappings(reproject=True)
    random.seed(2852026)
    np.random.seed(2852026)
    obs = Outcome()
    with ctx as scope, conf.set_temp("allow_internet", False):
        code = pytest.main(
            [
                "--hypothesis-seed=2852026",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
                "-m",
                "not remote_data and not array_compare",
                *files,
            ],
            plugins=[obs],
        )
    record = dict(
        files=checks,
        versions={p.__name__: p.__version__ for p in (astropy, np, reproject, pytest, hypothesis)},
        cases=len(obs.cases),
        outcomes=sha(json.dumps(obs.cases).encode()),
        notices=len(obs.notices),
        warnings=sha(json.dumps(obs.notices).encode()),
        counts={s: sum(r[2] == s for r in obs.cases) for s in ("passed", "failed", "skipped")},
        exit_code=int(code),
    )
    baseline = Path(__file__).resolve().parent.parent / "development285/tests-stock.json"
    if record != json.loads(baseline.read_bytes()):
        raise ValueError("upstream test records differ")
    record["scope"] = {
        k: getattr(scope, k)
        for k in (
            "hits",
            "sampled",
            "sample_fallbacks",
            "stores",
            "misses",
            "fallbacks",
            "projected",
            "restored",
            "retained_bytes",
        )
    }
    filename.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    raise SystemExit(code)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
