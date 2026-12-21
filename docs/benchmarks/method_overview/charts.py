"""Rebuild the five-job README chart and its interactive ten-project comparison."""

import argparse
import json
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.method_overview import graphic

HERE = Path(__file__).resolve().parent
HASH = "1cac055a767b2a4e32e045477113e856c5cc483455cd3defe6b494568c7f01f2"
BASE = "https://github.com/BowangLan/rastropy"
NOTES = {
    "eclipse_budget": (
        "BoxLeastSquares.power",
        "Read the ZTF observations, test 790,775,640 trial periods and save the candidate list. "
        "The times sum eight batches across separate machines.",
        "Both CSVs flagged the same lead. Its phase failed a later check on separate observations.",
        "Ratio of total search times. The interval resamples the eight matched batches.",
    ),
    "bls_screen": (
        "BoxLeastSquares.power",
        "Search both period ranges on all 33 stars. The times sum 66 grids across five machines. "
        "They exclude the independent verification.",
        "Every defined periodogram field matched. Both first maxima recovered 5 of 15 published "
        "periods in range. Another four had a matching tied peak.",
        "Ratio of total search times. The interval resamples targets within each runner.",
    ),
    "infrared_survey": (
        "bayesian_blocks",
        "Read 317,755 WISE exposures from FITS, stack visits, fit both bands and save a CSV. "
        "The fitting stage alone sped up by 80.48× on the elapsed clock.",
        "Both CSVs had 238 candidates. A total of 225 peaks fell within 90 days of a published "
        "date. All 823 objects were known flare hosts.",
        "Medians of job times and within-round ratios across 36 rounds.",
    ),
    "sparse_dispatch": (
        "bayesian_blocks",
        "Fit and screen two million simulated light curves on prepared arrays. "
        "Exposure reads and writing a catalog are outside the timer.",
        "All 7,338,268 boundaries matched, including cases where both methods missed the "
        "injected signal. These simulations include quiet and variable sources.",
        "Times sum all draws. The speedup is the median of the ratios on matched draws.",
    ),
    "gaussian_pruning": (
        "bayesian_blocks",
        "Read 434,164 Kepler measurements, fit GJ 1243 brightness changes, find flare candidates "
        "and write the resulting table.",
        "Both searches produced 5,974 candidates. Of 6,107 catalog flares, 4,527 shared at "
        "least two measurements with a candidate.",
        "Medians of job times and within-round ratios across 12 rounds.",
    ),
}


def load(*, refresh=False, git=False):
    path = HERE / "records.json"
    require(sha(path) == HASH, "overview records")
    if refresh or git:
        from docs.benchmarks.method_overview import records

        require(records.encode(records.snapshot(git=git)) == path.read_bytes(), "measurements")
    return json.loads(path.read_bytes())


def annotate(data):
    studies = {}
    for slug, row in data["searches"].items():
        name, detail = graphic.CASES[slug]
        function, task, outcome, interval = NOTES[slug]
        studies[slug] = dict(
            **row,
            name=name,
            detail=detail,
            method=function,
            prior="p0=0.05" if slug == "gaussian_pruning" else "ncp_prior=penalty",
            task=task,
            outcome=outcome,
            interval=interval,
            report=f"{BASE}/blob/main/docs/benchmarks/{slug}/README.md",
            source=f"{BASE}/tree/{row['revision']}",
            log=f"{BASE}/actions/runs/{row['run']}",
        )
    projects = []
    for p in data["projects"]:
        path = f"docs/benchmarks/development{p['study']}/REPORT.md"
        require((ROOT / path).is_file(), "missing project report")
        projects.append(dict(**p, report=f"{BASE}/blob/main/{path}"))
    return dict(searches=studies, projects=projects)


def artifacts(data):
    page = (HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "data slot")
    raw = json.dumps(annotate(data), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return {
        "times.svg": graphic.plot(data["searches"]),
        "times-mobile.svg": graphic.plot(data["searches"], True),
        "compare.html": page.replace("__DATA__", raw.replace("<", r"\u003c")),
    }


def build(*, check=False, refresh=False, git=False):
    data = load(refresh=refresh, git=git)
    for name, payload in artifacts(data).items():
        path = HERE / name
        if check:
            require(path.read_bytes() == payload.encode(), f"stale {name}")
        else:
            path.write_bytes(payload.encode())
    return graphic.summary(data["searches"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="compare files without changing them")
    cli.add_argument(
        "--refresh",
        action="store_true",
        help="recalculate all 15 examples from archived measurements",
    )
    cli.add_argument(
        "--git", action="store_true", help="also verify source commits for five searches"
    )
    print(build(**vars(cli.parse_args())))
