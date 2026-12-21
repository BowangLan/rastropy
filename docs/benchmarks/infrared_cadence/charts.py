"""Create or verify public artifacts after checking the paired journal and archived outcomes."""

import argparse

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_cadence import (
    analysis,
    balance,
    explore,
    graphic,
    replay,
    report,
    search,
    verify,
)


def tables(v, result):
    summary = analysis.summarize(v, result.calendar, result.outcomes)
    matched = balance.observed(v, result)
    return summary, matched


def artifacts(data, publication):
    v, result = data["field"], data["result"]
    s, b = tables(v, result)
    record = data["reference"]["result"]
    require(s["fits"] == record["fits"] and s["patterns"] == record["patterns"], "counts")
    require(len(data["visits"]) == 36 and len(data["costs"]) == 5, "cost records")
    content = explore.content(data, s)
    summary = dict(recovery=s, balance=b, costs=data["costs"], observations=record)
    files = {
        "summary.json": canonical(summary).decode() + "\n",
        "sources.csv": analysis.table(v, result.calendar, result.outcomes),
        "rates.csv": analysis.summary_csv(s),
        "visits.csv": analysis.csv_text(data["visits"]),
        "balance.csv": analysis.csv_text(b["rows"]),
        "compare.html": explore.html(content),
        "REPORT.md": "\n".join(
            [report.recovery(s), report.sampling(s, b), report.timing(data, s, publication)]
        ),
    }
    for mobile, suffix in ((False, ".svg"), (True, "-mobile.svg")):
        files["calendar" + suffix] = graphic.calendar(s, mobile)
        files["errors" + suffix] = graphic.errors(s, b, mobile)
        files["timing" + suffix] = graphic.timing(s, data["costs"], mobile)
    return files


def generate(*, check=False, git=False, full=False, refit=False):
    pinned = verify.publication()
    data = replay.read(git=git, full=full, refit=refit)
    files = artifacts(data, pinned)
    for name, content in files.items():
        path = search.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), "stale chart or report " + name)
        else:
            path.write_bytes(content.encode())
    print(f"{len(files)} files, {len(data['visits'])} visits, {data['costs']['cpu']['decision']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--git", action="store_true", help="check source files against the timed Git tree"
    )
    parser.add_argument("--check", action="store_true", help="compare output files byte for byte")
    parser.add_argument(
        "--full", action="store_true", help="also replay the detector on all saved edges"
    )
    parser.add_argument(
        "--refit", action="store_true", help="also refit all 95,490 series in Astropy"
    )
    generate(**vars(parser.parse_args()))
