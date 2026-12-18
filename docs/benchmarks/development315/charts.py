"""Render matched full-file comparisons and check alternative text."""

import argparse
import re

from analysis import results
from run import HERE, TIERS

from scripts.benchmark_charts import chart


def rows(data, arm):
    for name, n in TIERS.items():
        case = data[name]
        r, lo, hi = case["stock" if arm == "stock" else "other"]
        decision = case["decision" if arm == "stock" else "against_numpy"]
        note = {
            "Faster": "",
            "Slower": "Slower",
            "Inconclusive": "No clear gain",
            "Unstable control": "Unstable",
        }[decision]
        yield (
            f"{n:,} channels",
            f"{n * 22500:,} voxels",
            dict(
                stock=case["seconds"][arm] * 1000,
                scoped=case["seconds"]["current"] * 1000,
                ratio=r if case["stable"] else None,
                low=lo,
                high=hi,
                note=note,
            ),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = results()
    for arm, heading, baseline in [
        ("stock", "HI4PI · FITS to FITS", "Astropy"),
        ("numpy", "Both reuse the kernel", "NumPy"),
    ]:
        values = list(rows(data, arm))
        for mobile in (False, True):
            path = HERE / (arm + ("-mobile" if mobile else "") + ".svg")
            raw = chart(heading, values, mobile, stock_label=baseline).encode()
            if not check:
                path.write_bytes(raw)
            elif path.read_bytes() != raw:
                raise SystemExit(f"Stale plot {path}")
        if check:
            page = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{arm}\.svg" alt="([^"]+)"', page)
            ratios = [f"{v['ratio']:.2f}×" for _, _, v in values if v["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
                raise SystemExit(f"Check {arm} alternative text")


if __name__ == "__main__":
    main()
