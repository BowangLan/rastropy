"""Verify the recorded experiment before publishing any WISE timing chart."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.wise_history.tables import tabulate
from docs.benchmarks.wise_prefixes import report, study, verify


def interactive(result):
    template = (study.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "one local timing record")
    payload = dict(
        comparisons=result["comparisons"],
        rss=result["rss"],
        visits=[v for v in result["visits"] if v["round"] > 0],
        labels=report.LABEL,
        pairs=verify.PAIRS,
        names=report.QUESTIONS,
    )
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    require("<" not in text, "data only")
    return template.replace("__DATA__", text).encode()


def artifacts(result):
    return {
        "costs.json": canonical({k: result[k] for k in ("comparisons", "rss")}) + b"\n",
        "timings.csv": tabulate(result["visits"]),
        "comparison.svg": report.graphic(result).encode(),
        "comparison-mobile.svg": report.graphic(result, True).encode(),
        "REPORT.md": report.render(result).encode(),
        "compare.html": interactive(result),
    }


def publish(*, git=False, check=False):
    result = verify.read(git=git)
    for name, raw in artifacts(result).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == raw, "regenerate " + name)
        else:
            path.write_bytes(raw)
        print(name, len(raw), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="also verify the measured Git tree")
    cli.add_argument("--check", action="store_true", help="verify all reports in place")
    publish(**vars(cli.parse_args()))
