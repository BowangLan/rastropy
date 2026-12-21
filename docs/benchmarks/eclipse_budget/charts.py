"""Rebuild the seven- and 64-star comparison from all verified visits, without network requests."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_budget import analysis, graphic, report, study, verify


def interactive(result):
    page = (study.HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "template")
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return page.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(result, docs):
    return {
        "visits.csv": analysis.clocks_csv(result),
        **{
            f"observed-{key}.csv": study.table(analysis.rows(docs, key), study.app.SUMMARY).decode(
                "ascii"
            )
            for key in analysis.STRATEGIES
        },
        "budget.svg": graphic.chart(result),
        "budget-mobile.svg": graphic.chart(result, mobile=True),
        "compare.html": interactive(result),
        "REPORT.md": report.render(result, docs),
    }


def publish(*, git=False, check=False):
    docs = verify.all_records(git=git)
    result = analysis.compare(docs)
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
    cli.add_argument("--git", action="store_true", help="verify measurement sources")
    args = cli.parse_args()
    result = publish(**vars(args))
    for item in (*analysis.CLOCKS, "counts", "rss"):
        print(item, json.dumps(result[item], indent=2))
