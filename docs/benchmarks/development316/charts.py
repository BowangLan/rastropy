"""Recompute accessible paired timing figures for each measurement design."""

import argparse
import re

import followup
from analysis import LABEL, results
from run import HERE, SIZES

from scripts.benchmark_charts import chart


def series(records, tasks):
    for tier, task, row in records:
        if task not in tasks:
            continue
        alt = dict(
            guide="SDSS guide",
            fit="Fit and subtract",
            values="Evaluate model",
            basis="Basis matrix",
        )
        name = alt[task] if task != "guide" else LABEL["guide"]
        detail = "3,827 samples · 2 plots" if tier == "guide" else f"{SIZES[tier]:,} samples"
        point, lo, hi = row["stock"]
        yield (
            name,
            detail,
            dict(
                stock=row["ms"]["stock"],
                scoped=row["ms"]["current"],
                ratio=point if row["stable"] else None,
                low=lo,
                high=hi,
                note={
                    "Unstable control": "Unstable",
                    "Slower": "Slower",
                    "Inconclusive": "No clear gain",
                    "Faster": "",
                }[row["decision"]],
            ),
        )


def plots():
    base = list(results())
    yield "fits", "Complete fits", series(base, ("guide", "fit"))
    yield "values", "Cubic evaluation", series(base, ("values",))
    yield "basis", "Basis matrices", series(base, ("basis",))
    yield "shared", "One process", series(followup.results(), ("fit", "values", "basis"))


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("--check", action="store_true")
    check = arg.parse_args().check
    for file, title, rows in plots():
        data = list(rows)
        for mobile in (False, True):
            path = HERE / (file + ("-mobile" if mobile else "") + ".svg")
            body = chart(title, data, mobile).encode()
            if check:
                if path.read_bytes() != body:
                    raise ValueError(f"Stale chart {path}")
            else:
                path.write_bytes(body)
        if check:
            alt = re.search(rf'src="{file}\.svg" alt="([^"]+)"', (HERE / "README.md").read_text())
            shown = [
                f"{m['ratio']:.2f}×" if m["ratio"] is not None else "unstable" for _, _, m in data
            ]
            if not alt or re.findall(r"[0-9]+\.[0-9]+×|unstable", alt[1].lower()) != shown:
                raise ValueError(f"Update {file} alternative text")


if __name__ == "__main__":
    main()
