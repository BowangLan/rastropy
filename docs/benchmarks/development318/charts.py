"""Render the two workload comparisons and the one-call reference."""

import argparse
import re

from results import GRIDS, HERE, LABELS, grid, grids, guides

from scripts.benchmark_charts import chart


def row(label, detail, data, arm="stock", method=False):
    ratio, low, high = data["speed" if arm == "stock" else "extra"]
    decision = data["decision" if arm == "stock" else "incremental"]
    times = data["seconds"]
    values = dict(
        stock=1000 * times[arm],
        scoped=1000 * times["current"],
        low=low,
        high=high,
        ratio=ratio if data["stable"] else None,
        note={
            "Unstable control": "Unstable",
            "Faster": "",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
        }[decision],
    )
    if method:
        values["scope"] = "accelerate_wcs_overlays"
    return label, detail, values


def figures():
    variants = guides()
    labels = [
        "3 figures · partial tutorial",
        "6 figures · shared J2000 only",
        "6 figures · explicit TT epochs",
    ]
    rows = [
        row(title, desc, variants[name])
        for (name, title), desc in zip(LABELS.items(), labels, strict=True)
    ]
    yield "figures", "Radio maps · with plots", "Stock", rows
    values = grids()
    for arm in ("stock", "bulk"):
        rows = []
        for (key, (n, batch)), label in zip(grid.SHAPES.items(), GRIDS, strict=True):
            desc = (
                f"{label} · {batch:,} per call"
                if arm == "stock"
                else f"{(n - 1) // batch + 1:,} calls with Rastropy"
            )
            rows.append(row(f"{n:,} positions", desc, values[key], arm, method=arm == "stock"))
        if arm == "stock":
            yield "batches", "FK5 to Galactic", "Astropy", rows
        else:
            yield "bulk", "One stock call vs. batches", "One call", rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name, title, ref, rows in figures():
        for mobile in (False, True):
            image = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(title, rows, mobile, stock_label=ref, seconds_at_ms=10000).encode()
            if args.check:
                if image.read_bytes() != raw:
                    raise SystemExit("Refresh " + image.name)
            else:
                image.write_bytes(raw)
        if args.check:
            page = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{name}\.svg" alt="([^"]+)"', page)
            expected = [f"{v['ratio']:.2f}×" for _, _, v in rows if v["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit("Update description for " + name)
            if name == "batches":
                landing = (HERE.parents[2] / "README.md").read_text()
                path = "docs/benchmarks/development318/batches"
                tag = re.search(rf'src="{path}\.svg" alt="([^"]+)"', landing)
                if (
                    f'srcset="{path}-mobile.svg"' not in landing
                    or not tag
                    or re.findall(r"[\d.]+×", tag[1]) != expected
                ):
                    raise SystemExit("Update the README overlay chart")


if __name__ == "__main__":
    main()
