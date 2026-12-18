"""Use the README time scale for the full workflow and prepared-coordinate tests."""

import argparse
import json
import re

from analysis import summary
from run import HERE, ROOT

from scripts.benchmark_charts import chart

LABELS = (
    ("SunPy gallery", "Two reprojections and plots"),
    ("positions + observer", "1,048,576 positions · 1×1"),
    ("positions + observer", "4,194,304 positions · 2×2"),
    ("positions + observer", "16,777,216 positions · 4×4"),
)


def rows(data):
    for (title, detail), row in zip(LABELS, summary(data), strict=True):
        mid, low, high = row["ratios"][1]
        note = {
            "Inconclusive": "No clear gain",
            "Unstable control": "Unstable",
            "Slower": "Slower",
        }.get(row["decisions"][0], "")
        yield (
            title,
            detail,
            dict(
                stock=row["wall"][0],
                scoped=row["wall"][3],
                ratio=mid if row["stable"] else None,
                low=low,
                high=high,
                note=note,
            ),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    entries = list(rows(json.loads((HERE / "measurements.json").read_bytes())))
    for mobile, name in [(False, "solar.svg"), (True, "solar-mobile.svg")]:
        content = chart("Solar imaging · one CPU", entries, mobile).encode()
        path = HERE / name
        if args.check:
            if path.read_bytes() != content:
                raise SystemExit(f"Stale {name}")
        else:
            path.write_bytes(content)
    if args.check:
        expected = [f"{m['ratio']:.2f}×" for _, _, m in entries if m["ratio"] is not None]
        for page in (ROOT, HERE):
            source = (HERE / "solar.svg").relative_to(page).as_posix()
            mobile = (HERE / "solar-mobile.svg").relative_to(page).as_posix()
            text = (page / "README.md").read_text()
            alt = re.search(rf'src="{re.escape(source)}" alt="([^"]+)"', text)
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit(f"Stale solar speedups in {page}/README.md")
            if f'srcset="{mobile}"' not in text or "unstable" not in alt[1].lower():
                raise SystemExit(f"Missing mobile chart or unstable control in {page}/README.md")


if __name__ == "__main__":
    main()
