"""Reconstruct the API selection from the recorded public source references."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
SURVEY = ROOT / "docs/benchmarks/development229/raw/calls.json"
DIGEST = "e0ef27d683d5c82d41093d76875206a2089fd2f9383407f9d7c4878a65107ad1"


def ranking():
    raw = SURVEY.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected source survey")
    return json.loads(raw)["ranking"]


def select(counts, projects):
    """Reach 90% of sites in the training projects, keeping all ties."""
    scores = {}
    for key, row in counts.items():
        sites = sum(row[p] for p in projects)
        if sites:
            scores[key] = (sum(row[p] > 0 for p in projects), sites)
    total = sum(sites for _, sites in scores.values())
    mass = 0
    for score in sorted(scores.values(), reverse=True):
        mass += score[1]
        if mass * 10 >= 9 * total:
            return {key for key, value in scores.items() if value >= score}
    raise ValueError("Empty training set")


def coverage():
    counts = {}
    for row in ranking():
        key = row["target"]
        refs = Counter(ref["project"] for ref in row["references"])
        if (
            key in counts
            or not key.startswith("astropy.")
            or sum(refs.values()) != row["sites"]
            or sorted(refs) != sorted(row["projects"])
            or len(refs) != row["count"]
        ):
            raise ValueError(f"Invalid source counts for {key}")
        counts[key] = refs

    projects = set().union(*counts.values())
    baseline = select(counts, projects)
    # Add the most frequent remaining names for each project independently.
    # Additions for one project must not change which names another contributes.
    tested = baseline.copy()
    for project in sorted(projects):
        total = sum(row[project] for row in counts.values())
        mass = sum(counts[key][project] for key in baseline)
        extra = {k: v[project] for k, v in counts.items() if k not in baseline and v[project]}
        for score in sorted(set(extra.values()), reverse=True):
            if mass * 10 >= 9 * total:
                break
            group = {k for k, value in extra.items() if value == score}
            tested.update(group)
            mass += score * len(group)

    rows = {}
    for project in sorted(projects):
        heldout = select(counts, projects - {project})
        rows[project] = dict(
            sites=sum(row[project] for row in counts.values()),
            tested_sites=sum(counts[key][project] for key in tested),
            heldout_sites=sum(counts[key][project] for key in heldout),
        )
    return dict(
        survey_sha256=DIGEST,
        projects=rows,
        source_names=len(counts),
        source_sites=sum(r["sites"] for r in rows.values()),
        tested_names=len(tested),
        tested_sites=sum(r["tested_sites"] for r in rows.values()),
        heldout_sites=sum(r["heldout_sites"] for r in rows.values()),
        heldout_mean_fraction=mean(r["heldout_sites"] / r["sites"] for r in rows.values()),
        names=sorted(tested),
    )


def check_pairs(names, observed):
    expected = Counter((name, mode) for name in names for mode in ("auto", "astropy"))
    actual = Counter(observed)
    if actual != expected:
        raise ValueError(f"Missing {expected - actual}, unexpected {actual - expected}")
