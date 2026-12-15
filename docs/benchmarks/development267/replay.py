"""Run each candidate once and compare to the archived stock output hashes."""

import argparse
import hashlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
from report import GUIDE, report, require

import rastropy as r
from benchmarks.workloads import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--guide", required=True, type=Path)
    parser.add_argument("--frame", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(Path(__file__).with_name("measurements.json").read_bytes())
    report(data)
    for row in data["records"]:
        if row["confirmation"]:
            continue
        case, tier = row["case"], row["tier"]
        kwargs = dict(ccdproc_guide=args.guide) if case == GUIDE else dict(image_fits=args.frame)
        workload = build(case, tier, **kwargs)
        with warnings.catch_warnings(record=True) as seen, r.capture_dispatch() as trace:
            warnings.simplefilter("always")
            out = workload.candidate()
        require(not seen, [str(w.message) for w in seen])
        require(
            trace == {("ccdproc.cosmicray_median", "rust", "reflected spatial median"): 1}, trace
        )
        expected = row["gate"]["arrays"]["astropy"]
        require(set(expected) == set(out), case)
        for name, value in out.items():
            buf = io.BytesIO()
            np.save(buf, value, allow_pickle=False)
            require(
                hashlib.sha256(buf.getbuffer()).hexdigest() == expected[name], (case, tier, name)
            )
        print(f"{case} {tier} matched {len(out)} stock observations")


if __name__ == "__main__":
    main()
