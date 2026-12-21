"""Bind each dispatch record to the exact job, repository inputs and evidence files."""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.bls_dispatch import record, study
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical


class Series(NamedTuple):
    revision: str
    run: int
    jobs: tuple[int, int, int]
    sources: dict
    registry: str


TRIAL = Series(
    "c83ef63dfae2b4faef5d8212f0ec6c9cf66fe946",
    50833555061,
    (156886783628, 156886783691, 156886783134),
    dict(count=392, sha256="cf7ea2a22766df8e46dd7a79904d39f166e7b883d38e8427f07912d59c8198bd"),
    "92a539c79a3eba347824892fcecb4c1314518c22d4c66e4ace9dba745fbc29d6",
)
STANDARD = Series(
    "7ed81e770c72b03cbb9f95122a6657928f6c021a",
    50843986396,
    (156923254301, 156923254804, 156923254892),
    dict(count=392, sha256="53bb4cc6fd797a598bc79d4b489bed7b1918185bd48c70f0ac7c346a3c8829e1"),
    "11d77596eca1911da0ebc71c116770225db3837bb6da4d763773b06c2e0cf89e",
)
RUNS = {"trial": TRIAL, "standard": STANDARD}
FILES = {*record.FILES, "result.json"}
SCHEDULE = "4bcecdce775aca9e854fe2464e748c28fdf030fea0fe740a0b6229b76fec27f6"


def code(series, git):
    if git:
        require(record.sources(series.revision) == series.sources, "pinned sources")


def check_origin(raw, index, series):
    require(
        set(raw) == {"name", "revision", "run", "job", "artifact", "archive", "files"},
        "origin fields",
    )
    require(raw["revision"] == series.revision and set(raw["files"]) == FILES, "inputs")
    if index is None:
        require(raw["name"] == "local", "local check")
        require(all(raw[k] is None for k in ("artifact", "archive", "run", "job")), "local only")
    else:
        require(type(index) is int and 0 <= index < len(series.jobs), "job index")
        require(raw["job"] == series.jobs[index] and raw["run"] == series.run, "hosted job")
        require(raw["name"] == f"dispatch-{index}", "archive name")
        require(study.pilot.HEX.fullmatch(raw["archive"]), "archive digest")
        require(type(raw["artifact"]) is int and raw["artifact"] > 0, "archive number")
    require(all(study.pilot.HEX.fullmatch(h) for h in raw["files"].values()), "payload digests")


def verify(path, origin, series, index, *, external=False):
    check_origin(origin, index, series)
    expected = FILES | ({"origin.json"} if external else set())
    require({p.name for p in path.iterdir()} == expected, "complete file set")
    require({n: sha(path / n) for n in FILES} == origin["files"], "archived evidence")
    raw = (path / "result.json").read_bytes()
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "canonical result")
    hw = record.pilot.hardware((path / "hardware.json").read_bytes(), practice=True)["hardware"]
    require({"avx2", "fma"} <= set(hw["flags"]), "AVX2 and FMA")
    require(doc["host"]["schedule"] == SCHEDULE, "runtime guard")
    require(doc["native_tests"] >= 27, "native tests")
    reports = record.validate(
        path,
        doc,
        revision=series.revision,
        run=None if index is None else str(series.run),
        code=series.sources,
    )
    require(len({row["answers"] for row in reports}) == 1, "all answers identical")
    return dict(
        name=origin["name"],
        model=doc["host"]["model"],
        tests=doc["native_tests"],
        eligible=hw["eligible"],
        wide=doc["wide"],
        answers=reports[0]["answers"],
        controls=reports[-1]["controls"],
        libraries=[p["native"] for p in reports[1:]],
    )


def suffices(rows):
    require(len(rows) in (3, 4), "all requested allocations")
    names = [f"dispatch-{i}" for i in range(3)]
    require([r["name"] for r in rows] in (names, names + ["local"]), "allocation order")
    require(len({r["answers"] for r in rows}) == 1, "same archived answers")
    require(all(r["wide"] == (1_078_364 if r["eligible"] else 0) for r in rows), "routing")
    return {r["eligible"] for r in rows} == {False, True}


def inventory(label, series):
    path = study.HERE / f"{label}.json"
    require(sha(path) == series.registry, "registry")
    entries = json.loads(path.read_bytes())
    require(len(entries) in (3, 4), "all jobs")
    for i, doc in enumerate(entries):
        check_origin(doc, i if i < 3 else None, series)
    for k in ("job", "artifact", "archive"):
        require(len({v[k] for v in entries}) == len(entries), "unique " + k)
    return entries


def read(label, *, git=False):
    series = RUNS[label]
    code(series, git)
    rows = []
    for i, origin in enumerate(inventory(label, series)):
        path = study.HERE / "evidence" / label / origin["name"]
        rows.append(verify(path, origin, series, i if i < 3 else None))
    return dict(coverage=suffices(rows), rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--series", choices=RUNS, default="trial")
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--folder", type=Path)
    cli.add_argument("--number", type=int)
    args = cli.parse_args()
    if args.folder is not None:
        plan = RUNS[args.series]
        code(plan, args.git)
        entry = json.loads((args.folder / "origin.json").read_bytes())
        result = verify(args.folder, entry, plan, args.number, external=True)
    else:
        require(args.number is None, "--number requires --folder")
        result = read(args.series, git=args.git)
    print(json.dumps(result, sort_keys=True, indent=2))
