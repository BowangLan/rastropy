"""Compare all paired FITS catalog digests without reading any survey data."""

import argparse
import json
import re
from pathlib import Path

from benchmarks import masked_visits as study

HERE = Path(__file__).resolve().parent
NATIVE_HASH = "06a65f8281a5b183bb38ee501a28580977e5c8bff5aad4c277a8c0251dfaf1d3"
STOCK_HASH = "61b7a9b9f9670c69d4e056f4693d98f4949014585c855c3d9f05c64a7207d734"


def require(value, label):
    if not value:
        raise ValueError(f"FITS verification failed for {label}")


def read(path, driver):
    record = json.loads(path.read_text())
    require(record["tile"] == study.PINNED_REFERENCE["sha256"], "tile")
    expected = [
        HERE / driver,
        study.ROOT / "examples/visit_scatter.py",
        study.ROOT / "benchmarks/ztf.py",
        Path(study.__file__),
    ]
    require(record["scripts"] == {p.name: study.digest(p) for p in expected}, "scripts")
    return record


def check(native, stock):
    require(native["versions"] == stock["versions"], "runtime versions")
    require(1 <= stock["workers"] <= 7, "reference workers")
    require(native["step"] == 128, "sample interval")
    require(len(native["batches"]) == len(stock["batches"]) == 14, "batch count")
    totals = dict.fromkeys(("objects", "raw", "kept", "masked", "eligible", "sampled"), 0)
    for index, (r, other) in enumerate(zip(native["batches"], stock["batches"], strict=True)):
        require(r["group"] == index // 2 and r["start"] == totals["objects"] + 1, "order")
        require(128 <= r["eligible"] <= r["objects"] <= 65536, "object counts")
        require(r["sampled"] == (r["eligible"] - 2) // native["step"] + 2, "sample count")
        require(
            20 * r["eligible"] <= r["kept"] - r["masked"] <= r["kept"] <= r["raw"],
            "visit counts",
        )
        for name in ("fits", "original", "stock_sample"):
            require(re.fullmatch(r"[0-9a-f]{64}", r[name]), name)
        fields = ("group", "start", "objects", "raw", "kept", "masked", "eligible", "fits")
        expected = {name: r[name] for name in fields}
        require(other == expected, f"stock batch {index}")
        for name in totals:
            totals[name] += r[name]
    require(totals == native["totals"], "totals")
    require(totals["objects"] == study.PINNED_REFERENCE["object_rows"], "object total")
    require(totals["raw"] == study.PINNED_REFERENCE["raw_observations"], "visit total")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("stock", type=Path)
    args = parser.parse_args()
    if args.native.resolve() == HERE / "fits.json":
        require(study.digest(args.native) == NATIVE_HASH, "archived accelerated record")
    if args.stock.resolve() == HERE / "stock.json":
        require(study.digest(args.stock) == STOCK_HASH, "archived reference record")
    native = read(args.native, "fits_check.py")
    stock = read(args.stock, "fits_reference.py")
    print(json.dumps(check(native, stock), indent=2))


if __name__ == "__main__":
    main()
