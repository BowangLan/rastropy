"""Rebuild the method comparison from all verified visits, without network requests."""

import argparse
import json

from docs.benchmarks.bls_screen import analysis, graphic, report, study, verify
from docs.benchmarks.development275.schedule import require


def interactive(result):
    page = (study.HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "template")
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return page.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(result, docs):
    return {
        "visits.csv": analysis.visit_csv(result["systems"]),
        "budgets.csv": analysis.budget_csv(result["budgets"]),
        "comparison.svg": graphic.chart(result),
        "comparison-mobile.svg": graphic.chart(result, mobile=True),
        "compare.html": interactive(result),
        "REPORT.md": report.render(result, docs),
    }


def publish(*, git=False, grids=False, check=False):
    docs = verify.all_records(git=git, grids=grids)
    result = analysis.analyze(docs)
    for name, content in artifacts(result, docs).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), f"stale {path.name}")
        else:
            path.write_bytes(content.encode())
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="fail on a stale figure, table or report")
    cli.add_argument("--grids", action="store_true", help="reconstruct full period grids")
    cli.add_argument("--git", action="store_true", help="verify both source revisions")
    args = cli.parse_args()
    print(json.dumps(publish(**vars(args))["costs"], indent=2))
