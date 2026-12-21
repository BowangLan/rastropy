"""Recompute all review tables and figures from the paired exposures and fit archive."""

import argparse

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import (
    analysis,
    audit,
    explore,
    graphic,
    report,
    search,
    timing,
    verify,
)
from docs.benchmarks.infrared_cadence.analysis import csv_text


def cases(v, r):
    field = search.fields(v)
    rows = []
    for i, (j, k) in enumerate(zip(r.calendar.source, r.calendar.visit, strict=True)):
        row = dict(
            source=int(field.parents[j]), index=int(k), mjd=float(field.times[field.offsets[j] + k])
        )
        for d, length in zip(search.DAYS, r.calendar.lengths[i], strict=True):
            row[f"days{d}_ticks"] = int(length)
        for label, code in zip(search.LEVELS, r.kinds[i], strict=True):
            require(0 <= code < len(search.KINDS), "outcome code")
            row[label] = search.KINDS[code]
        rows.append(row)
    return rows


def artifacts(data):
    v, r = data["paired"], data["result"]
    observed, rows, s = analysis.summarize(v, r)
    info = audit.fingerprint(r)
    require(info["fits"] == s["original_fit_count"] + s["injected_fit_count"] == 57154, "all fits")
    s.update(
        empty=sum(p["visits"] == 0 and p["sample"] == "field" for p in observed),
        patterns=info["patterns"],
        fits=info["fits"],
        edges=info["counts"][0],
    )
    doc = explore.document(observed, rows, s, r)
    return {
        **timing.artifacts(data, doc),
        "summary.json": canonical(dict(summary=s, result=info)).decode() + "\n",
        "rates.csv": csv_text(rows),
        "observed.csv": csv_text(observed),
        "injections.csv": csv_text(cases(v, r)),
        "REPORT.md": report.original(observed, s) + "\n" + report.calendar(rows, s, doc),
        "recovery.svg": graphic.recovery(rows),
        "recovery-mobile.svg": graphic.recovery(rows, True),
        "compare.html": explore.html(doc),
    }


def render(*, check=False, refit=False, git=False):
    files = artifacts(verify.read(refit=refit, git=git))
    for name, content in files.items():
        path = search.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), "stale result " + name)
        else:
            path.write_bytes(content.encode())
    return len(files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="check the measured revision in Git")
    cli.add_argument(
        "--check", action="store_true", help="compare all output bytes without writing"
    )
    cli.add_argument(
        "--refit", action="store_true", help="also refit every series in stock Astropy"
    )
    print(render(**vars(cli.parse_args())), "artifacts")
