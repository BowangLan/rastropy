"""Rebuild the side-by-side chart, the offline comparison and the tables from the same inputs."""

import argparse
import json

from docs.benchmarks.astropy8_cost import analysis, graphic, verify
from docs.benchmarks.development275.schedule import require


def interactive(results):
    template = (verify.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    # Key order in each visit is its actual execution position.
    payload = json.dumps(results, allow_nan=False, separators=(",", ":"))
    return template.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(data):
    from docs.benchmarks.astropy8_cost import report

    results = analysis.panels(data)
    return {
        "visits.csv": analysis.visits(data),
        "estimates.csv": analysis.estimates(results),
        "comparison.svg": graphic.chart(results),
        "comparison-mobile.svg": graphic.chart(results, mobile=True),
        "compare.html": interactive(results),
        "REPORT.md": report.render(results, data),
    }


def publish(*, check=False, git=False):
    data = verify.load(git=git)
    for name, content in artifacts(data).items():
        path = verify.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), "rebuild " + name)
        else:
            path.write_bytes(content.encode())
    print(analysis.agreement(data))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="verify all generated files")
    cli.add_argument("--git", action="store_true", help="compare the measured Git snapshot")
    publish(**vars(cli.parse_args()))
