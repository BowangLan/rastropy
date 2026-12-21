"""Rebuild the observed, injected and timed comparisons from one verified record."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_controls import analysis, coverage, graphic, report, sample, verify


def interactive(data):
    raw = json.dumps(data, allow_nan=False, separators=(",", ":"))
    template = (verify.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    return template.replace("__DATA__", raw.replace("<", r"\u003c"))


def artifacts(data, pairs, meta):
    stats = data["stats"]
    require(meta["decisions"]["paired"] == len(pairs) == stats["counts"]["n"], "cohort size")
    require(data["inputs"]["sizes"][0] >= meta["exposures"], "combined table")
    table = dict(
        science=stats,
        coverage=data["coverage"],
        selection=meta,
        performance=data["costs"],
        checks=data["checks"]["results"],
        sizes=data["inputs"]["sizes"],
        revision=verify.REVISION,
        journal=verify.JOURNAL,
    )
    return {
        "summary.json": json.dumps(table, sort_keys=True, indent=2, allow_nan=False) + "\n",
        "outcomes.csv": analysis.csv_text(data["rows"]),
        "visits.csv": analysis.csv_text(data["visits"]),
        "comparison.svg": graphic.comparison(data),
        "comparison-mobile.svg": graphic.comparison(data, mobile=True),
        "outcomes.svg": graphic.outcomes(data),
        "outcomes-mobile.svg": graphic.outcomes(data, mobile=True),
        "coverage.svg": graphic.retention(data["coverage"]),
        "coverage-mobile.svg": graphic.retention(data["coverage"], mobile=True),
        "compare.html": interactive(analysis.display(data, pairs)),
        "REPORT.md": report.render(data, meta),
    }


def publish(*, git=False, check=False, prepare=False, refit=False):
    data = verify.verify(git=git, prepare=prepare, refit=refit)
    data["coverage"] = coverage.summarize(data)
    pairs = sample.selection()
    for key, text in artifacts(data, pairs, analysis.pairing(pairs)).items():
        path = verify.HERE / key
        if check:
            require(path.read_bytes() == text.encode(), "rebuild " + key)
        else:
            path.write_bytes(text.encode())
    print(data["stats"]["counts"])
    print(data["costs"]["cpu"])
    if prepare:
        print(data["preparation"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="check the acquisition commit")
    cli.add_argument("--refit", action="store_true", help="repeat all fits with stock Astropy")
    cli.add_argument("--prepare", action="store_true", help="audit the individual exposures")
    cli.add_argument("--check", action="store_true", help="verify tables and figures in memory")
    publish(**vars(cli.parse_args()))
