"""Reproduce the catalog writer, total job and offline comparison charts."""

import argparse
import json
import re

from docs.benchmarks.development346 import report
from scripts.benchmark_charts import GUIDES, chart, figure_source

HERE = report.HERE
CASES = {"write": "Write FITS", "job": "FITS to FITS"}


def panels(jobs):
    groups = {}
    for kind, title in CASES.items():
        sizes = dict(report.SIZES)
        if kind == "write":
            sizes["stress"] = report.STRESS
        rows = []
        for size, n in sizes.items():
            key = "write" if kind == "write" else "fits job"
            m = report.rows(jobs, size, tasks=(key,))[0]
            caption = {
                "medium": "10,000 targets · g band",
                "large": "105,783 targets · g band",
                "super": "105,783 targets · five bands",
                "stress": "Five bands repeated 8 times",
            }[size]
            rows.append(dict(m, caption=caption, size=size, name=f"{n:,} rows"))
        groups[kind] = dict(label=title, rows=rows)
    return groups


def svg(panel, mobile):
    full = panel["label"] == CASES["job"]
    return chart(
        "SDSS · " + panel["label"],
        [(r["name"], r["caption"], r) for r in panel["rows"]],
        mobile,
        previous_label="Selection" if full else None,
        show_saved=True,
        seconds_at_ms=1000,
    )


def interactive(groups):
    payload = json.dumps(groups, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    return (HERE / "fits.html").read_text().replace("RECORDS", payload)


def write(path, body, check):
    if check:
        if path.read_bytes() != body.encode():
            raise SystemExit(f"Stale {path}")
    else:
        path.write_text(body)


def main(check):
    groups = panels(report.load())
    for key, group in groups.items():
        for mobile in (False, True):
            filename = key + ("-mobile" if mobile else "") + ".svg"
            write(HERE / filename, svg(group, mobile), check)
        if check:
            for path in [HERE / "README.md", GUIDES / "fits.md"]:
                text, stem = figure_source(path, HERE / key)
                alt = re.search(
                    rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"',
                    text,
                )
                expected = [f"{r['ratio']:.2f}×" for r in group["rows"] if r["stable"]]
                if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                    raise SystemExit(f"Incorrect {key} alt text in {path}")
    write(HERE / "compare.html", interactive(groups), check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
