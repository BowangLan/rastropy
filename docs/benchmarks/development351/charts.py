"""Compare the original tutorial, the existing scopes and Minuit batching."""

import argparse
import json
import re

from analysis import scales, tutorial
from run import HERE

from scripts.benchmark_charts import chart


def row(name, detail, item):
    ratio, low, high = item["stock"]
    return (
        name,
        detail,
        dict(
            stock=1000 * item["times"][0],
            scoped=1000 * item["times"][-1],
            previous=1000 * item["times"][2] if len(item["times"]) == 4 else None,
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
        ("Full tutorial", "107 statements · 4 observations"),
        ("Both estimators", "Included in the full tutorial"),
        ("Minuit fits", "132 fits inside the estimators"),
        ("Energy slices", "41 calls inside the estimators"),
    ]
    yield (
        "tutorial",
        "H.E.S.S. · Spectrum fit",
        "Gammapy",
        [
            row(label, detail, item)
            for (label, detail), item in zip(labels, tutorial().values(), strict=True)
        ],
    )

    yield (
        "fits",
        "Fit.optimize()",
        "Gammapy",
        [
            row(
                f"{n:,} spectra",
                "4 H.E.S.S. exposures" if n == 4 else f"4 exposures repeated {n // 4:,} times",
                item,
            )
            for n, item in scales()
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
    rows = list(tutorial().values()) + [v for n, v in scales()]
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
                scoped_label="Rastropy",
                previous_label="Prior",
                show_saved=True,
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
