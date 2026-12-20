"""Independent untimed Astropy process and direct geometric checks of BASS rows."""

import argparse
import json
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.table import Table

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development360.run import images, inspect
from docs.benchmarks.development360.study import TASKS, cases, inputs
from examples.legacy_pixel_scales import CATALOG, SIZES, analyze


def direct(source, measured):
    # Reopen via Table, select by a Boolean mask and compute in the focal plane.
    records = Table.read(source)
    good = records[records["ccd_cuts"] == 0]
    require((len(records), len(good)) == (146792, 132312), "survey selection")
    rows = good[: len(measured)]
    for key in ("expnum", "ccdname", "filter"):
        np.testing.assert_array_equal(measured[key], rows[key])
    a, b, c, d = (np.array(rows[k], dtype=float) for k in ("cd1_1", "cd1_2", "cd2_1", "cd2_2"))
    # The CD columns need not be orthogonal. Pixel area uses the cross product.
    values = np.column_stack((np.hypot(a, c), np.hypot(b, d), np.abs(a * d - b * c)))
    values *= [3600, 3600, 3600**2]
    columns = np.column_stack([measured[k].value for k in ("scale_x", "scale_y", "area")])
    require(np.isfinite(columns).all() and (columns > 0).all(), "positive finite sizes")
    np.testing.assert_allclose(columns, values, rtol=1e-14, atol=0, equal_nan=False)
    return dict(
        exposures=len(np.unique(rows["expnum"])),
        max_relative=list(map(float, np.max(np.abs(columns / values - 1), axis=0))),
    )


def reference(folder):
    require("rastropy" not in sys.modules, "use a separate Astropy interpreter")
    report = {}
    for task in TASKS:
        for name, expected in inputs(task).items():
            require(sha(folder / name) == expected, name)
        checks = {}
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            if task in SIZES:
                with TemporaryDirectory() as temp:
                    output = Path(temp) / "pixels.fits"
                    result = analyze(folder / CATALOG, output, task)
                    gate = {"catalog": inspect("catalog", result, output)}
                    checks = direct(folder / CATALOG, Table.read(output))
            else:
                actions = images(task, folder)
                gate = {k: inspect(k, actions[k](), None) for k in cases(task)}
        report[task] = dict(gate=digest(canonical(gate)), **checks)
    require("rastropy" not in sys.modules, "Rastropy loaded")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, help="directory of verified survey inputs")
    print(json.dumps(reference(parser.parse_args().folder), indent=2, allow_nan=False))
