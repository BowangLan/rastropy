"""Build the SDSS FITS charts and offline survey comparison from all paired rounds."""

import argparse
import json
import re

from docs.benchmarks.development349 import report, survey_report
from scripts.benchmark_charts import chart

HERE = report.HERE
CASES = {
    "job": ("FITS to FITS", "fits job"),
    "read": ("Table.read", "read"),
    "write": ("Table.write", "write"),
}
CAPTIONS = {
    "medium": "10,000 quasars · g band",
    "large": "105,783 quasars · g band",
    "super": "105,783 quasars · five bands",
    "stress": "Repeated file · I/O only",
}


def panels(jobs, survey):
    result = {}
    for key, (title, task) in CASES.items():
        rows = []
        for size, n in report.SIZES.items():
            m = report.rows(jobs, size, tasks=[task])[0]
            rows.append(dict(m, size=size, name=f"{n:,} rows", caption=CAPTIONS[size]))
        result[key] = dict(title=title, rows=rows)
    result["survey"] = dict(
        title="Other surveys",
        rows=[
            dict(m, name=m["label"], caption=f"{m['rows']:,} rows")
            for m in survey_report.rows(survey)
        ],
    )
    return result


def graphics(key, panel, mobile):
    title = "Table.read · survey files" if key == "survey" else "SDSS · " + panel["title"]
    return chart(
        title,
        [(r["name"], r["caption"], r) for r in panel["rows"]],
        mobile,
        previous_label=None if key == "survey" else "Prior",
        show_saved=True,
        seconds_at_ms=1000,
    )


def interactive(groups):
    data = json.dumps(groups, allow_nan=False, ensure_ascii=False).replace("<", r"\u003c")
    return (HERE / "io.html").read_text().replace("RECORDS", data)


def main(check):
    def emit(name, data):
        path = HERE / name
        if check:
            if path.read_bytes() != data.encode():
                raise SystemExit(f"Stale {path}")
        else:
            path.write_text(data)

    groups = panels(report.load(), survey_report.load())
    emit("compare.html", interactive(groups))
    for key, panel in groups.items():
        for suffix in ("", "-mobile"):
            emit(key + suffix + ".svg", graphics(key, panel, bool(suffix)))
        if check:
            alt = re.search(rf'src="{key}\.svg" alt="([^"]+)"', (HERE / "README.md").read_text())
            expected = [f"{v['ratio']:.2f}×" for v in panel["rows"] if v["stable"]]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit(f"Wrong alternative text for {key}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
