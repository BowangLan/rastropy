"""Regenerate the light curve comparisons from original per-process clocks."""

import argparse
import re

from docs.benchmarks.development321.analysis import HERE, TIERS, bins, read, summary
from scripts.benchmark_charts import GUIDES, chart

FIGURES = {
    "callback": ("ZTF · Grouped scatter", "ztf-scatter"),
    "total": ("ZTF · Parquet to ECSV", "ztf-selection"),
    "kepler": ("Kepler · Six-hour bins", "kepler-scatter"),
}


def measurement(result):
    ratio, low, high = result["current"]
    return dict(
        stock=result["ms"]["stock"],
        scoped=result["ms"]["current"],
        stable=result["stable"],
        ratio=ratio if result["stable"] else None,
        low=low,
        high=high,
        note="" if result["stable"] else "Noisy repeat",
        control=result["control"],
    )


def rows(section):
    if section == "kepler":
        for host in ("hosted", "bins"):
            for mode, label in (("finite_times", "Finite times"), ("quality_zero", "Quality zero")):
                machine = "Hosted" if host == "hosted" else "Local"
                n = read(host)["records"][mode][0]["arms"]["stock"]["observed"]["samples"]
                yield (
                    f"{machine} · {label}",
                    f"{n:,} flux samples",
                    measurement(bins(mode, host=host)),
                )
    else:
        for tier in TIERS:
            d = read(tier)["records"][0]["arms"]["stock"]["data"]
            yield (
                f"{d['sources']:,} sources",
                f"{d['visits']:,} visits",
                measurement(summary(tier, section)),
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for section, (title, stem) in FIGURES.items():
        data = list(rows(section))
        for mobile in (False, True):
            target = HERE / (stem + ("-mobile" if mobile else "") + ".svg")
            raw = chart(title, data, mobile, seconds_at_ms=1000).encode()
            if not check:
                target.write_bytes(raw)
            elif target.read_bytes() != raw:
                raise SystemExit(f"Refresh {target.name}")
        if check:
            pages = [HERE / "README.md"]
            if section == "callback":
                pages.append(GUIDES / "catalogs.md")
            ratios = [f"{v['ratio']:.2f}×" for _, _, v in data if v["ratio"] is not None]
            for page in pages:
                alt = re.search(rf'src="[^"]*{stem}\.svg" alt="([^"]+)"', page.read_text())
                if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
                    raise SystemExit(f"Check {stem} description in {page}")


if __name__ == "__main__":
    main()
