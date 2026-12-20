"""Generate the original and rounded-grid comparison from the paired records."""

import argparse
import json

from docs.benchmarks.bls_precision import analysis, graphic, report, verify
from docs.benchmarks.bls_precision.study import HERE
from docs.benchmarks.development275.schedule import require


def emit(rows, total):
    template = (HERE / "explorer.html").read_text()
    require(template.count("@@DATA@@") == 1, "data insertion point")
    data = json.dumps(dict(rows=rows, total=total), allow_nan=False, separators=(",", ":"))
    return {
        "membership.svg": graphic.plot(rows, total),
        "membership-mobile.svg": graphic.plot(rows, total, True),
        "REPORT.md": report.table(rows, total),
        "changed.csv": report.observations(rows),
        "compare.html": template.replace("@@DATA@@", data.replace("<", r"\u003c")),
    }


def generate(*, git=False, full=False, check=False):
    matched = verify.pairs(git=git, full=full)
    rows = analysis.records(matched)
    summary = analysis.results(rows)
    output = emit(rows, summary)
    for name, text in output.items():
        path = HERE / name
        if check:
            require(path.read_bytes() == text.encode("utf-8"), f"out of date {name}")
        else:
            path.write_text(text)
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="compare to the committed files")
    p.add_argument("--git", action="store_true", help="verify the measured source trees")
    p.add_argument("--grids", action="store_true", help="regenerate all grids")
    args = p.parse_args()
    print(json.dumps(generate(check=args.check, git=args.git, full=args.grids), indent=2))
