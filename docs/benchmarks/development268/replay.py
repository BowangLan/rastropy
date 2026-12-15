"""Compare fresh outputs with the archived stock NumPy streams, including both plots."""

import argparse
import json
import warnings
from pathlib import Path

from report import GUIDE, JAC, ROOT, report, require, serialized

import rastropy as r
from benchmarks.workloads import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--guide", type=Path, required=True)
    parser.add_argument("--spectrum", type=Path, required=True)
    parser.add_argument("--atlas", type=Path, required=True)
    parser.add_argument("--stock", action="store_true", help="Also rerun the original Astropy")
    args = parser.parse_args()
    data = json.loads((ROOT / "measurements.json").read_bytes())
    report(data)
    for row in data["records"]:
        name, tier = row["case"], row["tier"]
        options = (
            {"specutils_guide": args.guide, "sdss_spectrum": args.spectrum}
            if name == GUIDE
            else {"solar_atlas": args.atlas}
        )
        job = build(name, tier, **options)
        require(job.fixture_metadata == row["fixture"], "selected inputs")
        expected = row["gate"]["arrays"]["astropy"]
        arms = {"rust": job.candidate, "numpy": job.controls["numpy"]}
        if args.stock:
            arms["astropy"] = job.reference
        for backend, run in arms.items():
            with warnings.catch_warnings(record=True) as seen, r.capture_dispatch() as calls:
                warnings.simplefilter("always")
                out = run()
            require(not seen, [str(w.message) for w in seen])
            if backend == "rust":
                routing = ("modeling.polynomial_fit", "rust", "polynomial Jacobian")
                require(calls == {routing: row["dispatch"][0]["calls"]}, "routing")
            else:
                require(not calls, "unexpected accelerated control")
            products = {"jac": out} if name == JAC else out
            require(set(products) == set(expected), name)
            for k, v in products.items():
                require(serialized(v) == expected[k], (name, tier, backend, k))
            if name == JAC and tier == "super":
                coordinate = out.view("<f8")[2024708, 1]
                require(coordinate.hex() == "0x1.13bc000000000p-38", "small coordinate")
            print(f"{name} {tier} {backend} matched {len(expected)} observations", flush=True)
            del products, out
        if job.resources is not None:
            job.resources.cleanup()


if __name__ == "__main__":
    main()
