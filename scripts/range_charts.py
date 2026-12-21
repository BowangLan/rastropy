"""Display verified ZTF extrema clocks for each callback and the complete file job."""

import argparse
import re

from docs.benchmarks.development329.analysis import HERE, TASKS, TIERS, read, summary
from scripts.benchmark_charts import GUIDES, chart

CALLS = {"minimum": "np.nanmin", "maximum": "np.nanmax"}
FIGURES = {
    "super": "ZTF · 15.9 million visits",
    "minimum": "ZTF · Grouped minimum",
    "maximum": "ZTF · Grouped maximum",
    "total": "ZTF · Parquet to ECSV",
}


def measurement(tier, task):
    doc = read(tier)
    m = summary(doc, task)
    if not m["stable"]:
        m.update(ratio=None, note="Noisy repeat")
    m.update(
        scope="accelerate_tables",
        arguments="aggregate=True",
        scope_label="accelerate_tables(aggregate=True)",
    )
    if task in CALLS:
        m["call"] = f"grouped.groups.aggregate({CALLS[task]})"
    counts = doc["records"][0]["arms"]["stock"]["data"]
    m["sources"] = counts["sources"]
    m["visits"] = counts["visits"]
    return m


def rows(figure):
    if figure == "super":
        for task in TASKS:
            m = measurement("super", task)
            name = f"groups.aggregate({CALLS[task]})" if task in CALLS else "Parquet to ECSV"
            yield name, f"{m['sources']:,} sources", m
    else:
        for tier in TIERS:
            m = measurement(tier, figure)
            yield f"{m['sources']:,} sources", f"{m['visits']:,} visits", m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for figure, title in FIGURES.items():
        data = list(rows(figure))
        stem = f"range-{figure}"
        for mobile in (False, True):
            target = HERE / (stem + ("-mobile" if mobile else "") + ".svg")
            raw = chart(title, data, mobile, seconds_at_ms=1000, show_saved=True).encode()
            if not check:
                target.write_bytes(raw)
            elif target.read_bytes() != raw:
                raise SystemExit(f"Refresh {target.name}")
        if check:
            page = GUIDES / "catalogs.md" if figure == "super" else HERE / "README.md"
            alt = re.search(rf'src="[^"]*{stem}\.svg" alt="([^"]+)"', page.read_text())
            ratios = [f"{v['ratio']:.2f}×" for _, _, v in data if v["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
                raise SystemExit(f"Check {stem} description in {page}")
            if f"{stem}-mobile.svg" not in page.read_text():
                raise SystemExit(f"Missing mobile version of {stem}")


if __name__ == "__main__":
    main()
