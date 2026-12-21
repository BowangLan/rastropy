"""Rebuild complete-grid charts, estimates and tables from verified Astropy comparisons."""

import argparse
import json
from html import escape

from docs.benchmarks.bls_complete import allocations, analysis, graphic, report, study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest


def details(rows):
    stars, records = analysis.units(rows)
    result = {}
    for i in stars:
        values = {"name": study.TARGETS[i]}
        for key in analysis.KEYS:
            settings = study.SETTINGS if key == "all" else (key,)
            values[key] = {
                clock: [sum(records[i, s, a][clock + "_ns"] for s in settings) for a in study.ARMS]
                for clock in analysis.CLOCKS
            }
        result[i] = values
    return result


def explorer(metrics, machines, rows):
    by_star = details(rows)
    groups = {}
    options = []
    for key, label, sample in report.labels(metrics, machines):
        n = len(sample["stars"])
        selected = " selected" if key == "combined" else ""
        text = f"{label} · {n}" if key in report.TITLE else f"Job {key[3:]} · {n} systems"
        options.append(f'<option value="{key}"{selected}>{escape(text)}</option>')
        groups[key] = dict(sample, title=label)
        for setting, result in sample["settings"].items():
            for clock in analysis.CLOCKS:
                for a, arm in enumerate(study.ARMS):
                    t = sum(by_star[i][setting][clock][a] for i in sample["stars"])
                    require(t == result[clock]["totals"][arm], "individual visits and totals")
    filters = "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in graphic.NAMES.items())
    data = json.dumps(dict(stars=by_star, samples=groups), allow_nan=False, separators=(",", ":"))
    return (
        (study.HERE / "explorer.html")
        .read_text()
        .replace("%%GROUPS%%", "".join(options))
        .replace("%%KEYS%%", filters)
        .replace("%%DATA%%", data.replace("<", "\\u003c"))
    ).encode()


def artifacts(*, git=False, grids=False, refit=False):
    original, more, _, counts = allocations.read(git=git, grids=grids, refit=refit)
    metrics, rows = analysis.compare(original, more)
    full = metrics["groups"]["combined"]
    require(full["stars"] == list(range(33)) and len(rows) == 528, "completed comparison")
    require(
        counts["maxima"] == dict(likelihood=123, snr=117, weighted_likelihood=76, weighted_snr=78),
        "known reference maxima",
    )
    return {
        "REPORT.md": report.page(metrics, original + more, counts),
        "comparison.svg": graphic.figure(full),
        "comparison-mobile.svg": graphic.figure(full, mobile=True),
        "visits.csv": analysis.table(rows),
        "estimates.json": (
            json.dumps(metrics, sort_keys=True, allow_nan=False, indent=2) + "\n"
        ).encode(),
        "compare.html": explorer(metrics, original + more, rows),
    }


def publish(*, check=False, **kw):
    for name, data in artifacts(**kw).items():
        path = study.HERE / name
        if check or path.exists():
            require(path.read_bytes() == data, "reproduce " + name)
        else:
            with path.open("xb") as f:
                f.write(data)
        print(name, len(data), digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("check", "git", "grids", "refit"):
        parser.add_argument("--" + flag, action="store_true")
    publish(**vars(parser.parse_args()))
