"""Diagnostic for the medium gain operation, with separate scope startup costs."""

import gc
import io
import logging
import sys
import warnings
from pathlib import Path
from time import perf_counter_ns

import ccdproc
import numpy as np
from astropy import units as u
from astropy.nddata import CCDData
from run import canonical, digest

import rastropy as r
from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import host, orders, require, sha
from rastropy import _native

ARMS = ("stock", "control", "uncertainties", "both")


def run(path):
    require(_native.build_info()["profile"] == "release", "release build")
    logging.getLogger().addHandler(logging.NullHandler())
    image = c._frame_input("medium", path)
    gain = 1.1 * u.electron / u.adu
    frame = ccdproc.create_deviation(
        CCDData(image, unit=u.adu), gain=gain, readnoise=5 * u.electron
    )

    def identify(value):
        output = c._Outputs()
        output.frame("corrected", value)
        result = {}
        for k, v in output.finish().items():
            fp = io.BytesIO()
            np.save(fp, v, allow_pickle=False)
            result[k] = digest(fp.getbuffer())
        return result

    initial = identify(frame)
    expected = identify(ccdproc.gain_correct(frame, gain))

    def visit(arm):
        durations = []
        entry = []
        gc.collect()
        for _ in range(8):
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                if arm == "both":
                    begin = perf_counter_ns()
                    with r.accelerate_ccdproc() as cp, r.accelerate_uncertainties() as ua:
                        result = ccdproc.gain_correct(frame, gain)
                    durations.append(perf_counter_ns() - begin)
                    require(cp.restored and not cp.spatial_medians, "CCDProc scope")
                elif arm == "uncertainties":
                    begin = perf_counter_ns()
                    with r.accelerate_uncertainties() as ua:
                        result = ccdproc.gain_correct(frame, gain)
                    durations.append(perf_counter_ns() - begin)
                else:
                    begin = perf_counter_ns()
                    result = ccdproc.gain_correct(frame, gain)
                    durations.append(perf_counter_ns() - begin)
                if arm in ("both", "uncertainties"):
                    require(ua.restored and ua.accepted == 1 and not ua.declined, "scope")
                require(not seen and identify(result) == expected, "output")
                require(identify(frame) == initial, "input")
                del result
        # Untouched scopes, including both entry and exit. Do not subtract
        # this time from the public operation.
        if arm == "both":
            for _ in range(8):
                begin = perf_counter_ns()
                with r.accelerate_ccdproc(), r.accelerate_uncertainties():
                    pass
                entry.append(perf_counter_ns() - begin)
        elif arm == "uncertainties":
            for _ in range(8):
                begin = perf_counter_ns()
                with r.accelerate_uncertainties():
                    pass
                entry.append(perf_counter_ns() - begin)
        return dict(gain=durations, empty=entry)

    output = dict(
        host=host(),
        driver=sha(Path(__file__)),
        binary=sha(Path(_native.__file__)),
        source=sha(path),
        arrays=expected,
        input=initial,
    )
    output["warmup"] = {arm: visit(arm) for arm in ARMS}
    output["rounds"] = [dict(order=row, arms={a: visit(a) for a in row}) for row in orders(ARMS, 8)]
    return output


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    Path(sys.argv[2]).write_bytes(canonical(result) + b"\n")
    print("Matched gain and input on all visits")
