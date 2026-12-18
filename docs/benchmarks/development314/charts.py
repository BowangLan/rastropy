"""Render the tutorial and isolated scaling comparisons from their raw records."""

import argparse
import re

from analysis import scale, tutorial
from run import HERE
from scaling import SIZES

from scripts.benchmark_charts import chart


def row(title, size, v):
    ratio, low, high = v["stock"]
    note = {
        "Faster": "",
        "Inconclusive": "No clear gain",
        "Slower": "Slower",
        "Unstable control": "Unstable",
    }[v["decision"]]
    return (
        title,
        size,
        dict(
            stock=1000 * v["seconds"]["stock"],
            scoped=1000 * v["seconds"]["current"],
            ratio=ratio if v["stable"] else None,
            low=low,
            high=high,
            note=note,
        ),
    )


def charts():
    labels = [
        ("Crab spectrum", "All 107 statements"),
        ("Both flux estimates", "Original and new energy bins"),
        ("Remaining time", "Includes scope setup"),
    ]
    yield (
        "tutorial",
        "Gammapy · H.E.S.S.",
        [row(label, desc, v) for (label, desc), v in zip(labels, tutorial().values(), strict=True)],
        1000,
    )
    data = scale("hosted.json")
    yield (
        "blocks",
        "Covariance blocks",
        [
            row(
                f"{n * 5:,} parameters",
                f"{n} copies · {n * 5 // 2} selected" if n > 1 else "Original block · 5 selected",
                data[key],
            )
            for key, (n, _) in SIZES.items()
        ],
        10000,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for name, title, rows, threshold in charts():
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(
                title, rows, mobile, seconds_at_ms=threshold, stock_label="Gammapy"
            ).encode()
            if not check:
                path.write_bytes(raw)
            elif path.read_bytes() != raw:
                raise SystemExit(f"Regenerate {path.name}")
        if check:
            page = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{name}\.svg" alt="([^"]+)"', page)
            ratios = [f"{v['ratio']:.2f}×" for _, _, v in rows if v["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
                raise SystemExit(f"Refresh {name} description")


if __name__ == "__main__":
    main()
