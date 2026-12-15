"""Audit the published ten-project evidence without private source bundles."""

import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
NOTES = DOCS / "workflow-notes"
EVIDENCE = DOCS / "workflow-evidence"
BENCH = DOCS / "benchmarks"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def links(tracked):
    n = 0
    paths = [DOCS / "workflow-mix.md", ROOT / "README.md", DOCS / "coordinates.md"]
    for path in paths + sorted(NOTES.glob("*.md")):
        check(path in tracked, f"unpublished report {path.name}")
        for href in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            url = urlsplit(href)
            if url.scheme or not url.path:
                continue
            destination = (path.parent / unquote(url.path)).resolve()
            check(destination in tracked, f"{path.name} links to unpublished {href}")
            n += 1
    return n


def reports(tracked):
    editions = load(NOTES / "index.json")
    for item in editions:
        path = NOTES / item["file"]
        check(path in tracked and sha(path) == item["sha256"], item["file"])
    check(len(set(item["file"] for item in editions)) == len(editions), "duplicate report")
    profile = EVIDENCE / "profile.json"
    original = load(profile)
    record = load(NOTES / "project-results.json")
    check(record["selection_profile_sha256"] == sha(profile), "project profile mismatch")
    projects = record["projects"]
    fields = ("id", "project", "engineering_weight", "population_weight")
    for a, b in zip(original["projects"], projects, strict=True):
        check(all(a[k] == b[k] for k in fields), f"project selection changed for {a['id']}")
        check(type(b["qualified_100x_vote"]) is bool, "non-boolean speed vote")
    votes = sum(p["qualified_100x_vote"] for p in projects)
    check(len(projects) == record["engineering_denominator"] == 10, "project denominator")
    check(record["engineering_target"] == 9, "project target")
    check(record["qualified_project_speed_votes"] == votes, "project votes")
    check(record["overall_100x_for90percent_achieved"] is (votes >= 9), "outcome")
    return len(editions), votes


def calls():
    index = EVIDENCE / "source-index.json"
    profile = EVIDENCE / "profile.json"
    imports = load(BENCH / "development211/downstream-imports.json")
    direct = load(BENCH / "development218/direct_calls.json")
    check(sha(profile) == direct["profile"] == imports["profile_sha256"], "survey profile")
    check(sha(index) == direct["source_index"] == imports["index_sha256"], "source index")
    check(sha(BENCH / "development218/direct_calls.py") == direct["driver"], "scanner")
    sources = {k: v for group in load(index)["artifacts"] for k, v in group["files"].items()}
    files = direct["files"]
    check(files == imports["files"] and len(files) == 49, "source inventory")
    projects = {p["id"] for p in load(profile)["projects"]}
    check({m["project"] for m in files.values()} == projects, "project membership")
    for path, meta in files.items():
        check(sources[path]["sha256"] == meta["sha256"], f"source digest for {path}")
    ranking = direct["ranking"]
    check(len({row["target"] for row in ranking}) == len(ranking) == direct["targets"], "targets")
    for row in ranking:
        refs = row["references"]
        check(len(refs) == row["sites"], "call count")
        owners = sorted({ref["project"] for ref in refs})
        check(owners == row["projects"] and len(owners) == row["count"], "project incidence")
        for ref in refs:
            check(files[ref["file"]]["project"] == ref["project"], "call owner")
            check(ref["line"] > 0 and ref["import_line"] > 0 and ref["column"] >= 0, "position")
    check(sum(r["sites"] for r in ranking) == direct["sites"] == 563, "total sites")
    check(sum(r["count"] >= 2 for r in ranking) == 24, "shared targets")
    return len(ranking)


def replay_observations(tracked):
    """Verify the new observations separately from the historical selection."""
    import sys

    root = BENCH / "development264"
    manifest = root / "observations.json"
    check(manifest in tracked, "missing observation manifest")
    edition = next(
        item for item in load(NOTES / "index.json") if item["file"] == "project-results.json"
    )
    supplement = edition["supplement"]
    check(ROOT / supplement["path"] == manifest, "supplement path")
    check(supplement["sha256"] == sha(manifest), "supplement digest")
    sources = {
        p["project"]: p["supplement"]
        for p in load(NOTES / "project-results.json")["projects"]
        if "supplement" in p
    }
    check(set(sources) == {"lenstronomy", "spectral-cube"}, "downstream supplements")
    check(all(ROOT / path in tracked for path in sources.values()), "unpublished supplement")
    files = load(manifest)["sha256"]
    expected = {
        f"raw/{arm}-{label}.json" for arm in ("stock", "reuse") for label in ("original", "a", "b")
    }
    expected.update(
        f"raw/radio-{arm}-{label}.json" for arm in ("stock", "scoped") for label in ("a", "b")
    )
    check(set(files) == expected, "observation matrix")
    for name, digest in files.items():
        path = root / name
        check(path in tracked and sha(path) == digest, f"observation digest {name}")
    for recipe in ("lensing", "radio"):
        directory = root / recipe
        for filename in ("compare.py", "replay.py", "uv.lock", "pyproject.toml"):
            check(directory / filename in tracked, f"missing {recipe} {filename}")
    # report.py runs both comparisons, checks the model grids, and re-derives
    # all five plot series without importing the notebook dependencies.
    subprocess.run(
        [sys.executable, "-B", "-S", "report.py"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        check=True,
    )
    return len(files)


def main():
    # Only the index can tell an ignored local artifact from a published one.
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    tracked = {ROOT / name for name in names.decode().split("\0") if name}
    tracked.update(
        parent for path in tuple(tracked) for parent in path.parents if parent.is_relative_to(ROOT)
    )
    n = links(tracked)
    count, votes = reports(tracked)
    workers = replay_observations(tracked)
    print(
        f"{count} records, {n} local links, {calls()} call targets, "
        f"{workers} replay workers, {votes}/10 qualified projects"
    )


if __name__ == "__main__":
    main()
