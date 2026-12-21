"""Build the two ARM charts, offline inspection view, evidence tables and report."""

import argparse
import json

from docs.benchmarks.arm_bls import analysis, graphic, verify
from docs.benchmarks.development275.schedule import require


def interactive(results):
    template = (verify.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    data = json.dumps(results, separators=(",", ":"), allow_nan=False)
    return template.replace("__DATA__", data.replace("<", r"\u003c"))


def artifacts(data):
    from docs.benchmarks.arm_bls import report

    results = analysis.panels(data)
    return {
        "comparison.svg": graphic.chart(results),
        "comparison-mobile.svg": graphic.chart(results, mobile=True),
        "compare.html": interactive(results),
        "visits.csv": analysis.visits(results),
        "estimates.csv": analysis.estimates(results),
        "REPORT.md": report.render(results, data),
    }


def publish(*, git=False, check=False):
    data = verify.load(git=git)
    for file, content in artifacts(data).items():
        path = verify.HERE / file
        if check:
            require(path.read_bytes() == content.encode(), "rebuild " + file)
        else:
            path.write_bytes(content.encode())
    for label, item in data.items():
        for clock, values in item["estimates"].items():
            primary = values["stock / rust"]
            print(label, clock, primary["median"], graphic.verdict(primary))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="require identical output files")
    cli.add_argument("--git", action="store_true", help="check the sources at the measured commit")
    publish(**vars(cli.parse_args()))
