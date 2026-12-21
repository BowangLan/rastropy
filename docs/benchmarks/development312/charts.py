"""Generate both display sizes directly from the archived paired trials."""

import argparse
import re

from analysis import LABELS, results
from run import HERE
from work import CASES, SIZES, TIERS

from scripts.benchmark_charts import GUIDES, chart, figure_source


def row(label, detail, measured):
    mid, lo, hi = measured["speed"]
    note = {
        "Unstable repeat": "Unstable",
        "Inconclusive": "No clear gain",
        "Slower": "Slower",
    }.get(measured["verdict"], "")
    return (
        label,
        detail,
        dict(
            stock=measured["ms"]["stock"],
            scoped=measured["ms"]["current"],
            ratio=None if note == "Unstable" else mid,
            low=lo,
            high=hi,
            note=note,
        ),
    )


def figures():
    data = results()
    yield (
        "fits",
        "Solar line fits",
        [
            row(
                f"{data[t]['fit_gate']['solver']['windows']} windows",
                f"{SIZES[t]:,} samples",
                data[t]["fit"],
            )
            for t in TIERS
        ],
    )
    yield (
        "profiles",
        "Full solar atlas",
        [
            row(LABELS[i], detail, data["super"][case])
            for i, (case, detail) in enumerate(
                zip(
                    CASES,
                    (
                        "Narrow absorption line",
                        "One analytic Jacobian",
                        "All samples in range",
                        "495 windows and residuals",
                    ),
                    strict=True,
                )
            )
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name, title, rows in figures():
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(title, rows, mobile, seconds_at_ms=1000).encode()
            if args.check:
                if path.read_bytes() != raw:
                    raise ValueError(f"Chart drift in {path.name}")
            else:
                path.write_bytes(raw)
        if args.check:
            expected = [f"{m['ratio']:.2f}×" for _, _, m in rows if m["ratio"] is not None]
            pages = [HERE / "README.md"]
            if name == "profiles":
                pages.append(GUIDES / "evidence.md")
            for page in pages:
                readme, stem = figure_source(page, HERE / name)
                alt = re.search(rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"', readme)
                if (
                    not alt
                    or re.findall(r"[\d.]+×", alt[1]) != expected
                    or f'srcset="{stem}-mobile.svg"' not in readme
                ):
                    raise ValueError(f"Update {stem} figure description")


if __name__ == "__main__":
    main()
