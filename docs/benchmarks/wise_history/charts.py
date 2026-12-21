"""Rebuild the published WISE results from the two observed decision files."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.wise_history import graphic, report, study, tables, verify


def interactive(science, timing):
    template = (study.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "single chart dataset")
    payload = dict(
        observed=science["observed"],
        costs=timing["comparisons"],
        days=search.DAYS,
        signals=list(report.LEVELS.items()),
        pulses=[
            {k: p[k] for k in ("days", "level", "all", "observed")} for p in science["recovery"]
        ],
    )
    text = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    require("<" not in text, "only data")
    return template.replace("__DATA__", text).encode()


def artifacts(science, timing, csvs):
    costs = {k: timing[k] for k in ("comparisons", "rss")}
    return {
        "science.json": canonical(science) + b"\n",
        "costs.json": canonical(costs) + b"\n",
        "timings.csv": tables.tabulate(timing["visits"]),
        "sources.csv": tables.tabulate(csvs["sources"]),
        "first_visits.csv": tables.tabulate(csvs["visits"]),
        "settings.csv": tables.tabulate(csvs["settings"]),
        "timing.svg": graphic.timing(timing).encode(),
        "timing-mobile.svg": graphic.timing(timing, True).encode(),
        "alerts.svg": graphic.alerts(science).encode(),
        "alerts-mobile.svg": graphic.alerts(science, True).encode(),
        "compare.html": interactive(science, timing),
        "REPORT.md": report.render(science, timing).encode(),
    }


def publish(*, git=False, check=False):
    v, answers, timing = verify.read(git=git)
    science, rows = tables.science(v, answers)
    for name, data in artifacts(science, timing, rows).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == data, "rebuild " + name)
        else:
            path.write_bytes(data)
        print(name, len(data), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="also compare the measured Git tree")
    cli.add_argument("--check", action="store_true", help="verify existing reports in place")
    publish(**vars(cli.parse_args()))
