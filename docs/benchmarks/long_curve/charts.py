"""Rebuild logged times, boundaries and controls without timing another million-point fit."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.long_curve import analysis, graphic, report, run, verify


def interactive(results):
    template = (run.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    panels = {}
    for n, item in results.items():
        obs = item["observation"]
        panels[n] = dict(
            **{stage: item[stage] for stage in analysis.STAGES},
            peak=item["peak"],
            rounds=[[i + 1, run.ORDERS[i][1]] for i in item["rounds"]],
            boundaries=obs["boundaries"],
            injected=obs["injected"],
        )
    payload = json.dumps(panels, allow_nan=False, separators=(",", ":"))
    return template.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(doc):
    results = analysis.summarize(doc)
    return {
        "visits.csv": analysis.visits(doc),
        "estimates.csv": analysis.estimates(results),
        "comparison.svg": graphic.chart(results),
        "comparison-mobile.svg": graphic.chart(results, mobile=True),
        "compare.html": interactive(results),
        "REPORT.md": report.render(doc, results),
    }


def publish(*, git=False, check=False):
    doc = verify.read(git=git)
    for name, content in artifacts(doc).items():
        path = run.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), f"stale {path.name}")
        else:
            path.write_bytes(content.encode())
    return doc["digest"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="check all public artifacts")
    cli.add_argument("--git", action="store_true", help="check measured Git sources")
    args = cli.parse_args()
    print("27 verified visits", publish(**vars(args)))
