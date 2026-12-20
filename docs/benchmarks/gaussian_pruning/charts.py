"""Render a self-contained explorer and the GitHub charts from checked rounds."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import digest
from docs.benchmarks.gaussian_pruning import graphic, report, verify
from docs.benchmarks.gaussian_pruning.study import HERE


def products(records):
    rows = report.summaries(records)
    template = (HERE / "explorer.html").read_text()
    require(template.count("__ROWS__") == 1, "placeholder")
    data = json.dumps(rows, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    return {
        "REPORT.md": report.report(rows),
        "cost.svg": graphic.plot(rows),
        "cost-mobile.svg": graphic.plot(rows, small=True),
        "compare.html": template.replace("__ROWS__", data.replace("<", "\\u003c")),
    }


def build(check=False, git=False):
    for name, content in products(verify.all_records(git=git)).items():
        path = HERE / name
        raw = content.encode()
        if check:
            require(raw == path.read_bytes(), f"outdated {name}")
        else:
            path.write_bytes(raw)
        print(name, len(raw), digest(raw))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="also check source at both revisions")
    parser.add_argument("--check", action="store_true", help="verify all charts without writing")
    build(**vars(parser.parse_args()))
