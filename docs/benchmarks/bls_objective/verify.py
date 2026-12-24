"""Verify SNR journals, compare the exact likelihood inputs, and refit peak trials offline."""

import argparse
import json
from collections import Counter
from typing import NamedTuple

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_objective import study
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.eclipse_selection import verify as prior
from docs.benchmarks.eclipse_selection.completion import ties
from docs.benchmarks.keller_sample.verify import read as binary
from examples import keller_population as app

REVISION = "755b9ec0f39d075112bafef047ff6d246664f161"
RUNS = {"known": 50730246362, "gaia": 50730249095}
JOBS = {
    "known": [156542252491, 156542252620, 156542252442, 156542252457, 156542252309],
    "gaia": [
        156542263606,
        156542263478,
        156542263558,
        156542263201,
        156542263575,
        156542263557,
        156542263536,
        156542263489,
        156542263517,
        156542263850,
        156542263538,
        156542263506,
        156542263514,
        156542263690,
        156542263581,
        156542263573,
        156542265546,
        156542265499,
        156542265583,
        156542265682,
        156542265568,
        156542265624,
    ],
}
SOURCES = dict(
    count=356,
    all="6bfe275dcc89622c6530c8034134584b1253ac57693ce9da918f257b9c54b527",
    package="606ebcf55896e9be8fa7c34885808cd693a93d096c591f45d7f2823eb73f0f78",
)
BASE = "5b23b28a7a8d7512be3a9c67100ffe8710cdd7405e4761479596a43fcd22dafe"
INVENTORY = {
    "known": "62c806395c3c5f0473bf830d79bd246c106a5a1e5afcef3110d4a488b0675838",
    "gaia": "e6e9ad8aa08ad352c238fd7656248b51649173b5fcd922fcc1c2e36dcec0f915",
}
PERIODS = {"known": 428_950_215, "gaia": 4_731_207_631}


class VisitSet(NamedTuple):
    index: int
    case: str
    job: int
    model: str
    science: dict
    visits: list


class Batch(NamedTuple):
    head: dict
    records: list[VisitSet]
    builds: dict


def source_check():
    require(study.sources(REVISION) == SOURCES, "measurement revision")
    require(study.previous() == BASE, "older Rust revision")
    require({g: len(rows) for g, rows in JOBS.items()} == study.PARTS, "job register")
    require(len(set(sum(JOBS.values(), []))) == sum(study.PARTS.values()), "distinct jobs")


def header(head, group, shard, practice):
    require(head["group"] == group and head["shard"] == shard, "job identity")
    require(head["practice"] is practice, "practice flag")
    order = study.plan(group, shard, practice)
    require(canonical(head["plan"]) == canonical(order), "visit plan")
    study.check_host(head)
    require(head["base"] == (BASE if group == "known" else None), "previous sources")
    if not practice:
        require(head["sources"] == SOURCES and head["host"]["revision"] == REVISION, "code")
        require(head["run"] == str(RUNS[group]) and head["attempt"] == "1", "workflow run")
    return order


def decode(raw, group, shard, *, practice=False):
    """Verify the complete ordered byte stream and the reference for each repeated result."""
    lines = raw.splitlines(keepends=True)
    require(len(lines) >= 4, "truncated journal")
    head, *events, end = map(json.loads, lines)
    require(raw == b"".join(canonical(x) + b"\n" for x in (head, *events, end)), "encoding")
    order = header(head, group, shard, practice)
    total = sum(len(row[2]) for row in order)
    require(len(events) == total, "complete visits")
    footer = dict(complete=True, visits=total, prefix=digest(b"".join(lines[:-1])))
    require(canonical(end) == canonical(footer), "footer")
    pids, builds, records = set(), {}, []
    sequence = iter(events)
    for i, case, arms in order:
        visits = []
        for pos, arm in enumerate(arms):
            event = next(sequence)
            fields = {"index", "case", "visit"}
            require(event["index"] == i and event["case"] == case, "input order")
            if not pids:
                fields.add("stack")
                require(digest(canonical(event["stack"])) == study.STACK == prior.STACK, "stack")
            if pos == 0:
                fields.add("science")
                science = event["science"]
            visit = event["visit"]
            require(visit["pid"] not in pids, "interpreter reused")
            pids.add(visit["pid"])
            variant = study.timing.variant(arm)
            if variant and variant not in builds:
                fields.add("build")
                builds[variant] = event["build"]
                study.check_build(builds[variant])
                build = dict(builds[variant])
                require(build.pop("jackknife_variance_lanes") in (4, 8), "CPU capabilities")
                require(digest(canonical(build)) == prior.BUILD, "build settings")
            expected = head["binaries"][variant]["native"] if variant else None
            require(visit["native"] == expected, "loaded native library")
            require(set(event) == fields, "host, build, modules or outputs changed")
            require(set(visit) == {"arm", "pid", "clocks", "kib", "native", "outcome"}, "visit")
            for b in science["bands"]:
                require(set(visit["clocks"][b]) == {"grid", "search", "route"}, "measurement")
            study.check_visit(visit, arm, science)
            visits.append(visit)
        records.append(
            VisitSet(i, case, JOBS[group][shard], head["host"]["model"], science, visits)
        )
    require(builds.keys() == head["binaries"].keys(), "missing implementation")
    return Batch(head, records, builds)


def read(group, shard, expected):
    key = f"{group}{shard:02d}"
    raw = (study.HERE / f"{key}.jsonl").read_bytes()
    require(digest(raw) == expected, "record digest")
    return decode(raw, group, shard)


def inventory(group):
    require(group in INVENTORY, "unpublished sample")
    path = study.HERE / f"{group}-digests.json"
    require(sha(path) == INVENTORY[group], "journal index")
    hashes = json.loads(path.read_bytes())
    keys = {f"{group}{i:02d}" for i in range(study.PARTS[group])}
    require(set(hashes) == keys and len(set(hashes.values())) == len(keys), "journal inventory")
    return hashes


def common(record, old):
    """Only the ranking may change between the two fits, never the data or period axis."""
    doc = record.science
    meta = doc["inputs"]
    if record.case == "known":
        require(meta["name"] == old["name"], "known binary")
        require(canonical(meta["info"]["pre"]) == canonical(old["initial"]), "initial cuts")
    else:
        require(canonical(meta) == canonical(old["inputs"]), "same injections and observations")
    require(doc["bands"].keys() == old["bands"].keys(), "same grid coverage")
    for key, b in doc["bands"].items():
        base = old["bands"][key]
        require(b["objective"] == "snr" and base["objective"] == "likelihood", "objectives")
        for field in (
            "sizes",
            "input_sha256",
            "state",
            "layouts",
            "oversample",
            "baseline_days",
            "df",
            "widths",
        ):
            require(canonical(b[field]) == canonical(base[field]), f"changed {field}")
        require(b["sha256"]["period"] == base["sha256"]["period"], "period order")
        require(b["no_fit"] == base.get("no_fit", []), "no-fit positions")


def refit_band(series, key, b, *, grids=False, refit=False):
    """Rebuild grid positions, then ask stock Astropy about the stored winners and failures."""
    t, x = series.time, series.flux
    model = BoxLeastSquares(t, x)
    ids = ties.indices(b)
    large = type(b["ties"]) is dict
    if grids:
        periods, widths, df = study.gaia.grid(key, float(np.ptp(t)))
        require(df == b["df"] and digest(periods) == b["sha256"]["period"], "period axis")
        state = snapshot(model, t, x, periods, widths)[0]
        require(digest(canonical(state)) == b["state"], "grid and model state")
        require(np.array_equal(periods[ids], ties.tied_trials(key, b, ids)), "maximum periods")
        del periods
    else:
        _, widths, _ = study.gaia.grid(key, 0.0005)
    require(widths.tolist() == b["widths"], "width array")
    checked = ids if refit else ids[:1]
    membership = ties.memberships(b) if large else None
    for start in range(0, len(checked), ties.CHUNK):
        pid = checked[start : start + ties.CHUNK]
        p = ties.tied_trials(key, b, pid)
        fit = model.power(p, widths, objective="snr", method="fast", oversample=10)
        require(np.all(fit.power == b["peak"]), "tied peak")
        require(fit.power.tobytes() == fit.depth_snr.tobytes(), "SNR power")
        if start == 0:
            mask = model.transit_mask(t, p[0], fit.duration[0], fit.transit_time[0])
            pick = app.candidate((fit, 0, mask)) | {"index": int(ids[0])}
            require(canonical(pick) == canonical(b["candidate"]), "first fit")
            require(digest(mask) == b["sha256"]["mask"], "selected exposures")
        if large:
            delta = t[np.newaxis, :] - fit.transit_time[:, np.newaxis]
            half = p[:, np.newaxis] * 0.5
            separation = abs(np.remainder(delta + half, p[:, None]) - half)
            bits = np.packbits(separation < fit.duration[:, None] / 2, bitorder="little", axis=1)
            require(np.array_equal(bits, membership[start : start + len(pid)]), "membership bits")
        else:
            for j in range(len(pid)):
                row = b["ties"][start + j]
                selected = model.transit_mask(t, p[j], fit.duration[j], fit.transit_time[j])
                require(digest(selected) == row["mask"], "tied mask")
    if refit and b["no_fit"]:
        invalid = np.array(b["no_fit"], dtype=np.int64)
        p = ties.tied_trials(key, b, invalid)
        result = model.power(p, widths, objective="snr", method="fast", oversample=10)
        require(np.isneginf(result.power).all(), "no-fit reference")
    return len(checked)


def original_gaia():
    pairs, _ = prior.assemble(prior.registry())
    require(len(pairs) == 384, "original survey")
    return {(p.index, p.case): p for p in pairs}


def check_batch(batch, originals=None, *, grids=False, refit=False):
    """Keep the SNR checks independent of the labels used later to score changes."""
    group = batch.head["group"]
    practice = batch.head["practice"]
    if practice or group == "known":
        photometry = None
    else:
        photometry = signals.load()
        names = signals.sources()
        if originals is None:
            originals = original_gaia()
    counts = Counter()
    for row in batch.records:
        i, case = row.index, row.case
        inputs = None if photometry is None else (names[i], photometry[names[i]])
        series, meta = study.prepare(i, case, practice, rows=inputs)
        study.check_science(row.science, series, meta)
        if not practice:
            if group == "known":
                old = binary(i)["science"]
            else:
                old = originals[i, case].block["science"]
            common(row, old)
        counts["visits"] += len(row.visits)
        counts["cases"] += 1
        bands = row.science["bands"]
        counts["eligible"] += int(bool(bands))
        for key, b in bands.items():
            checks = refit_band(series, key, b, grids=grids, refit=refit)
            counts["maxima_checked"] += checks
            counts["maxima"] += len(ties.indices(b))
            counts["periods"] += b["sizes"][1]
            counts["no_fit"] += len(b["no_fit"])
            counts["delegated" if b["no_fit"] else "native"] += 1
    if refit:
        require(counts["maxima"] == counts["maxima_checked"], "unchecked ties")
    return counts


def read_group(group, hashes, *, grids=False, refit=False):
    batches = [
        read(group, shard, hashes[f"{group}{shard:02d}"]) for shard in range(study.PARTS[group])
    ]
    reference = original_gaia() if group == "gaia" else None
    known = group == "known"
    # Preserve both columns in the exported dict even if every grid took the same path.
    counts = Counter(native=0, delegated=0, no_fit=0)
    results = {}
    for batch in batches:
        require(batch.head["binaries"] == batches[0].head["binaries"], "mixed libraries")
        counts.update(check_batch(batch, reference, grids=grids, refit=refit))
        for row in batch.records:
            key = (row.index, row.case)
            require(key not in results, "duplicate participant")
            results[key] = row
    cases = ("known",) if known else signals.CASES
    keys = [(i, c) for i in range(33 if known else 64) for c in cases]
    require(results.keys() == set(keys), "missing participants")
    require(counts["cases"] == len(keys), "case count")
    require(counts["visits"] == len(keys) * (6 if known else 2), "process count")
    require(counts["eligible"] == (33 if known else 383), "eligible")
    require(counts["periods"] == PERIODS[group], "trial count")
    require(counts["native"] + counts["delegated"] == counts["eligible"] * 2, "dispatch")
    return [results[k] for k in keys], counts, batches[0].head["binaries"], reference


def known_records(*, git=False, grids=False, refit=False):
    if git:
        source_check()
    known, k, build, _ = read_group("known", inventory("known"), grids=grids, refit=refit)
    return known, dict(known=dict(k), binaries=build)


def all_records(*, git=False, grids=False, refit=False):
    known, report = known_records(git=git, grids=grids, refit=refit)
    build = report["binaries"]
    gaia, g, other, original = read_group("gaia", inventory("gaia"), grids=grids, refit=refit)
    require(build["current"] == other["current"], "different current build")
    return known, gaia, original, dict(report, gaia=dict(g))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="verify Git package and protocol")
    parser.add_argument("--grids", action="store_true", help="reconstruct complete period axes")
    parser.add_argument("--refit", action="store_true", help="refit every equal peak and no-fit")
    parser.add_argument("--batch", choices=tuple(JOBS))
    parser.add_argument("--shard", type=int)
    parser.add_argument("--sha")
    args = parser.parse_args()
    if args.batch:
        if args.git:
            source_check()
        record = read(args.batch, args.shard, args.sha)
        stats = check_batch(record, grids=args.grids, refit=args.refit)
        print(record.head["binaries"], record.head["host"]["model"])
        print(dict(stats))
    elif "gaia" not in INVENTORY:
        print(known_records(git=args.git, grids=args.grids, refit=args.refit)[-1])
    else:
        print(all_records(git=args.git, grids=args.grids, refit=args.refit)[-1])
