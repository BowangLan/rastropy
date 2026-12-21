"""Rebuild the selection figures, phase viewer and report from verified measurements."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_selection import analysis as a
from docs.benchmarks.eclipse_selection import folds, graphic, report, verify
from docs.benchmarks.eclipse_selection.sample import HERE


def interactive(rows, coords, bands, result, counts):
    page = (HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "template")
    data = dict(rows=rows, folds=coords, bands=bands, result=result, counts=counts)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return page.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(pairs, counts):
    rows = a.panel(pairs)
    summary = a.summarize(rows)
    bands = [b for p in pairs for b in a.band_records(p)]
    coords = folds.display(pairs, rows)
    return {
        "stars.csv": a.to_csv(rows),
        "bands.csv": a.to_csv(bands),
        "recoveries.svg": graphic.selection(summary, rows),
        "recoveries-mobile.svg": graphic.selection(summary, rows, mobile=True),
        "cost.svg": graphic.cost(summary),
        "cost-mobile.svg": graphic.cost(summary, mobile=True),
        "compare.html": interactive(rows, coords, bands, summary, counts),
        "REPORT.md": report.render(summary, rows, bands, counts),
    }


def publish(*, git=False, grids=False, refit=False, check=False):
    pairs, counts = verify.read(git=git, grids=grids, refit=refit)
    for name, value in artifacts(pairs, counts).items():
        path = HERE / name
        if check:
            require(path.read_bytes() == value.encode(), f"stale {name}")
        else:
            path.write_bytes(value.encode())
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="fail on any difference")
    cli.add_argument("--git", action="store_true", help="check source manifests")
    cli.add_argument("--grids", action="store_true", help="reconstruct every trial frequency")
    cli.add_argument("--refit", action="store_true", help="refit all compressed ties and no-fits")
    print(json.dumps(publish(**vars(cli.parse_args())), indent=2))
