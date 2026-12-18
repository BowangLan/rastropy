"""Compare nested science timings and the separate synthetic scans."""

import argparse
import json
import re

from analysis import scaling, tutorial
from run import HERE
from scaling import SIZES

from scripts.benchmark_charts import chart


def row(name, detail, item):
    ratio, low, high = item["stock"]
    return (
        name,
        detail,
        dict(
            stock=1000 * item["times"][0],
            scoped=1000 * item["times"][-1],
            ratio=ratio if item["stable"] else None,
            low=low,
            high=high,
            note={
                "Faster": "",
                "Inconclusive": "No clear gain",
                "Unstable": "Noisy repeat",
                "Slower": "Slower",
            }[item["decision"]],
        ),
    )


def charts():
    labels = [
        ("Crab spectrum", "All 107 statements"),
        ("Both flux estimates", "Two sets of energy bins"),
        ("Sensitivity searches", "41 calls to the estimator"),
    ]
    yield (
        "tutorial",
        "Gammapy · H.E.S.S.",
        "Gammapy",
        [
            row(label, detail, item)
            for (label, detail), item in zip(labels, tutorial().values(), strict=True)
        ],
    )
    values = scaling()
    yield (
        "grids",
        "Synthetic · 100 trials",
        "Scalar",
        [
            row(f"{n:,} spectra × {m:,} bins", f"{100 * n * m:,} trial-bin pairs", values[tier])
            for tier, (n, m) in SIZES.items()
        ],
    )


def comparison(check):
    """Refresh only the offline page's data block, preserving the hand-written markup."""
    path = HERE / "compare.html"
    page = path.read_text()
    start = '<script id="measurements" type="application/json">\n'
    if page.count(start) != 1:
        raise ValueError("Missing or ambiguous measurement block")
    left, block = page.split(start)
    _, right = block.split("</script>", 1)
    rows = list(tutorial().values())
    if not all(r["stable"] for r in rows):
        raise ValueError("Unstable repeat on the interactive chart")
    data = json.dumps(rows, indent=2, allow_nan=False)
    refreshed = left + start + data + "\n</script>" + right
    if check:
        if page != refreshed:
            raise SystemExit("Refresh the offline comparison with charts.py")
    else:
        path.write_text(refreshed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    comparison(check)
    for name, title, baseline, rows in charts():
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                stock_label=baseline,
                scoped_label="Grid" if name == "grids" else "Rastropy",
            ).encode()
            if not check:
                path.write_bytes(raw)
            elif path.read_bytes() != raw:
                raise SystemExit(f"Regenerate {path}")
        if check:
            page = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{name}\.svg" alt="([^"]+)"', page)
            labels = [f"{d['ratio']:.2f}×" for _, _, d in rows if d["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != labels:
                raise SystemExit(f"Update {name} alt text")


if __name__ == "__main__":
    main()
