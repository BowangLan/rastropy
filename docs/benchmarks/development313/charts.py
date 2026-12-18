"""Regenerate the CCDProc comparison from verified paired timing samples."""

import argparse
import re

from analysis import series
from run import HERE

from scripts.benchmark_charts import chart

LABELS = {
    "reduction": "CCDProc guide",
    "multiply": "Multiply by gain",
    "subtract": "Subtract background",
}
DETAILS = {
    "guide": "31 statements",
    "medium": "512 × 544 pixels",
    "large": "1,536 × 1,568 pixels",
    "super": "4,128 × 2,080 pixels",
}


def rows():
    for case in series():
        data = case["pairs"][0]
        times = case["seconds"]
        if not case["stable"]:
            raise ValueError("Inspect control before plotting")
        yield (
            LABELS[case["case"]],
            DETAILS[case["tier"]],
            dict(
                stock=times["stock"] * 1000,
                scoped=times["current"] * 1000,
                ratio=data["ratio"],
                low=data["low"],
                high=data["high"],
                note="No clear gain" if data["decision"] == "Inconclusive" else "",
            ),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    points = list(rows())
    for mobile in (False, True):
        path = HERE / ("ccd-mobile.svg" if mobile else "ccd.svg")
        content = chart("CCD image arithmetic", points, mobile).encode()
        if not check:
            path.write_bytes(content)
        elif path.read_bytes() != content:
            raise SystemExit(f"Regenerate {path.name}")
    if check:
        page = (HERE / "README.md").read_text()
        alt = re.search(r'src="ccd.svg" alt="([^"]+)"', page)
        ratios = [f"{s['ratio']:.2f}×" for _, _, s in points]
        if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
            raise SystemExit("Refresh the CCD chart description")


if __name__ == "__main__":
    main()
