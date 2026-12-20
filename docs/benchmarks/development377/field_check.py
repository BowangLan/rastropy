"""Untimed check of dispatch on each column view plus an end-to-end output check."""

import argparse
import gc
from pathlib import Path
from unittest.mock import patch

import numpy as np
from astropy.io.fits import connect
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development377.observed import observed
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.study import TASKS, expected, route
from rastropy import _fits_masks as masks


def check(folder, tier):
    live = connect.read_table_fits, connect.table_to_hdu, np.isnan
    original = masks._NumericTests.isnan
    seen = []
    reference = truth(tier)
    numeric = [s for s in reference["columns"] if s["code"] in "ED"]
    if tier == "fibers":
        numeric = []

    def record(self, array):
        plan = self.fields.get(array.ctypes.data)
        require(plan is not None, "foreign address")
        dtype, shape, strides, packed = plan
        require(
            type(array) is np.ndarray
            and dtype == array.dtype
            and shape == array.shape
            and strides == array.strides,
            "field view",
        )
        result = original(self, array)
        require((result is False) == (packed is None), "empty mask")
        seen.append(packed is not None)
        return result

    with (
        patch.object(masks._NumericTests, "isnan", record),
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_tables(masks=True),
    ):
        info = observed(folder, tier)
    require(live == (connect.read_table_fits, connect.table_to_hdu, np.isnan), "restoration")
    require({"|".join(k): v for k, v in calls.items()} == route("current", tier), "dispatch")
    require(seen == ["mask" in s for s in numeric], "masked fields")
    require(info == expected(tier), (tier, info, expected(tier)))
    return len(seen), sum(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--cases", choices=TASKS, nargs="+", default=TASKS)
    args = parser.parse_args()
    data.conf.allow_internet = False
    require(masks.supported() and __debug__, "stack")
    for tier in args.cases:
        count, masked = check(args.inputs, tier)
        print(tier, count, "matched field views,", masked, "numeric masks", flush=True)
        gc.collect()
