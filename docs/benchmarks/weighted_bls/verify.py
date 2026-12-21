"""Verify the 396 weighted visits and replay the winning boxes independently."""

import argparse
import json
from collections import Counter
from typing import NamedTuple

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection import verify as builds
from docs.benchmarks.eclipse_selection.completion import ties
from docs.benchmarks.keller_sample.verify import read as original
from docs.benchmarks.weighted_bls import audit, study
from examples import keller_population as app

REVISION = "826c8878dc2a53ab13af576a33272e28b7d06530"
RUN = 50746882260
JOBS = dict(
    likelihood=[156594619600, 156594619493, 156594619559, 156594619578, 156594619246],
    snr=[156594619622, 156594619614, 156594619607, 156594619459, 156594619498],
)
SOURCES = dict(
    count=366,
    all="7ee39f02cdc72ccaca7023e5e71da94131e55f812045819a1bd5b39f4b4c2195",
    current="4031cc0b1e03ee90ea78f0d55bd2e65ecaba0c71dbeee2c04e63d48cc8787d3c",
    preview="16b2be181dcdbb3934ae4ed94393afe932e780ca546621d91a06c2352641e7ce",
)
INVENTORY = "bcff7b5591f0401667b00566dddcf4bce37a38e445801a4027f27c2a40606740"


class Record(NamedTuple):
    index: int
    objective: str
    job: int
    model: str
    science: dict
    visits: list

    @property
    def case(self):
        # Use exactly the known-binary timing estimator of the unweighted study.
        return "known"


class Batch(NamedTuple):
    head: dict
    records: list[Record]


def header(head, objective, shard, practice):
    require(
        head["practice"] is practice and head["objective"] == objective and head["shard"] == shard,
        "batch",
    )
    study.check_host(head)
    require(head["sources"].keys() == SOURCES.keys(), "source fields")
    if not practice:
        require(head["run"] == str(RUN) and head["attempt"] == "1", "registered attempt")
        require(head["sources"] == SOURCES and head["host"]["revision"] == REVISION, "revision")
    return study.plan(objective, shard, practice)


def decode(raw, objective, shard, *, practice=False):
    lines = raw.splitlines(keepends=True)
    require(len(lines) >= 4, "truncated journal")
    head, *events, end = map(json.loads, lines)
    order = header(head, objective, shard, practice)
    require(raw == b"".join(canonical(e) + b"\n" for e in (head, *events, end)), "encoding")
    n = sum(len(arms) for _, arms in order)
    require(len(events) == n, "visit count")
    require(
        canonical(end)
        == canonical(dict(complete=True, visits=n, prefix=digest(b"".join(lines[:-1])))),
        "footer",
    )
    pids, known, sequence, records = set(), {}, iter(events), []
    for index, arms in order:
        visits = []
        for j, arm in enumerate(arms):
            event = next(sequence)
            fields = {"index", "visit", "stack", "host", "build"}
            require(event["index"] == index and event["host"] == head["host"], "index and host")
            require(digest(canonical(event["stack"])) == study.base.STACK == builds.STACK, "stack")
            if not j:
                fields.add("science")
                science = event["science"]
            require(set(event) == fields, "output drift or event shape")
            visit = event["visit"]
            require(set(visit) == {"arm", "pid", "clocks", "kib", "native", "outcome"}, "visit")
            for key in study.BANDS:
                require(set(visit["clocks"][key]) == {"grid", "search", "route"}, "timed stages")
            require(visit["pid"] not in pids, "interpreter reuse")
            pids.add(visit["pid"])
            variant = study.timing.variant(arm)
            if variant:
                require(
                    head["binaries"][variant]["native"] == visit["native"], "loaded native library"
                )
                require(known.setdefault(variant, event["build"]) == event["build"], "build drift")
                build = dict(event["build"])
                study.base.check_build(build)
                require(build.pop("jackknife_variance_lanes") in (4, 8), "lanes")
                require(digest(canonical(build)) == builds.BUILD, "build settings")
            else:
                require(visit["native"] is None and event["build"] is None, "stock isolation")
            study.base.check_visit(visit, arm, science)
            visits.append(visit)
        records.append(
            Record(index, objective, JOBS[objective][shard], head["host"]["model"], science, visits)
        )
    require(known.keys() == head["binaries"].keys(), "both builds")
    return Batch(head, records)


def source_check():
    require(study.sources(REVISION) == SOURCES, "Git tree")
    require(
        set(JOBS) == set(study.OBJECTIVES) and all(len(j) == 5 for j in JOBS.values()),
        "job registry",
    )
    require(len(set(sum(JOBS.values(), []))) == 10, "distinct jobs")


def read(objective, shard, expected):
    raw = (study.HERE / f"{objective}{shard:02d}.jsonl").read_bytes()
    require(digest(raw) == expected, "registered journal")
    return decode(raw, objective, shard)


def inventory():
    path = study.HERE / "journals.json"
    require(sha(path) == INVENTORY, "registered inventory")
    data = json.loads(path.read_bytes())
    require(set(data) == {f"{o}{i:02d}" for o in JOBS for i in range(5)}, "job coverage")
    require(len(set(data.values())) == 10, "distinct journals")
    return data


def refit(series, key, band, *, grids=False, all_ties=False):
    t, x, e = series[:3]
    model = BoxLeastSquares(t, x, dy=e)
    objective = band["objective"]
    ids = ties.indices(band)
    if grids:
        p, widths, df = study.grid(key, float(np.ptp(t)))
        require(df == band["df"] and digest(p) == band["sha256"]["period"], "complete period axis")
        state = snapshot(model, t, x, p, widths)[0]
        require(digest(canonical(state)) == band["state"], "weighted input and model state")
        require(np.array_equal(p[ids], ties.tied_trials(key, band, ids)), "tied periods")
        del p
    else:
        widths = study.grid(key, 0.0005)[1]
    require(widths.tolist() == band["widths"], "width array")
    checked = ids if all_ties else ids[:1]
    packed = ties.memberships(band) if type(band["ties"]) is dict else None
    for start in range(0, len(checked), ties.CHUNK):
        chosen = checked[start : start + ties.CHUNK]
        period = ties.tied_trials(key, band, chosen)
        fit = model.power(period, widths, objective=objective, method="fast", oversample=10)
        require(np.all(fit.power == band["peak"]), "refitted maximum")
        score = fit.log_likelihood if objective == "likelihood" else fit.depth_snr
        require(fit.power.tobytes() == score.tobytes(), "score field")
        if start == 0:
            mask = model.transit_mask(t, period[0], fit.duration[0], fit.transit_time[0])
            selected = app.candidate((fit, 0, mask)) | {"index": int(ids[0])}
            require(canonical(selected) == canonical(band["candidate"]), "first refit")
            require(digest(mask) == band["sha256"]["mask"], "first membership")
        if packed is None:
            for i, p in enumerate(period):
                m = model.transit_mask(t, p, fit.duration[i], fit.transit_time[i])
                require(digest(m) == band["ties"][start + i]["mask"], "equal membership")
        else:
            half = 0.5 * period[:, None]
            delta = t[None, :] - fit.transit_time[:, None]
            offset = np.abs((delta + half) % period[:, None] - half)
            bits = np.packbits(offset < fit.duration[:, None] * 0.5, bitorder="little", axis=1)
            require(np.array_equal(bits, packed[start : start + len(chosen)]), "packed membership")
    if all_ties and band["no_fit"]:
        missing = ties.tied_trials(key, band, np.asarray(band["no_fit"]))
        fit = model.power(missing, widths, objective=objective, method="fast", oversample=10)
        require(np.isneginf(fit.power).all(), "missing fits")
    return len(checked)


def common(doc, old):
    """Only weight and score are free to change. Compare raw order and settings."""
    require(doc["decision"]["labels"].keys() == old["decision"]["labels"].keys(), "label set")
    for name, row in doc["decision"]["labels"].items():
        require(row["period"] == old["decision"]["labels"][name]["period"], "published period")
    for key, band in doc["bands"].items():
        prior = old["bands"][key]
        for k in (
            "sizes",
            "input_sha256",
            "layouts",
            "oversample",
            "baseline_days",
            "df",
            "widths",
        ):
            require(canonical(band[k]) == canonical(prior[k]), f"changed {k}")
        require(band["sha256"]["period"] == prior["sha256"]["period"], "same periods")
        require(band["state"] != prior["state"], "uncertainties missing")


def check_batch(batch, *, grids=False, all_ties=False):
    counts = Counter()
    for row in batch.records:
        series, meta = study.prepare(row.index, batch.head["practice"])
        doc = row.science
        study.check_science(doc, series, meta, row.objective)
        if not batch.head["practice"]:
            old = original(row.index)["science"]
            require(meta["name"] == old["name"] and meta["info"]["pre"] == old["initial"], "sample")
            common(doc, old)
        counts.update(targets=1, visits=len(row.visits), observations=len(series.time))
        for key, band in doc["bands"].items():
            counts["trials"] += band["sizes"][1]
            counts["maxima"] += len(ties.indices(band))
            counts["missing"] += len(band["no_fit"])
            counts["delegated" if band["no_fit"] else "native"] += 1
            counts["checked"] += refit(series, key, band, grids=grids, all_ties=all_ties)
            box = audit.check(series, band, True)
            counts["residual"] += int(box["residual"])
            counts["mask_difference"] += int(box["bins_only"] + box["mask_only"] > 0)
    if all_ties:
        require(counts["maxima"] == counts["checked"], "all maxima")
    return counts


def all_records(*, git=False, grids=False, all_ties=False):
    if git:
        source_check()
    hashes = inventory()
    records, totals, binaries = {}, {}, None
    for objective in study.OBJECTIVES:
        rows, counts = [], Counter(native=0, delegated=0, missing=0)
        for i in range(study.timing.SHARDS):
            b = read(objective, i, hashes[f"{objective}{i:02d}"])
            if binaries is None:
                binaries = b.head["binaries"]
            require(binaries == b.head["binaries"], "same two builds")
            counts.update(check_batch(b, grids=grids, all_ties=all_ties))
            rows.extend(b.records)
        rows.sort(key=lambda r: r.index)
        require([r.index for r in rows] == list(range(33)), "target coverage")
        require(
            (counts["observations"], counts["trials"], counts["visits"]) == (20879, 428950215, 198),
            "complete",
        )
        require(counts["native"] + counts["delegated"] == 66, "dispatch")
        records[objective], totals[objective] = rows, dict(counts)
    for a, b in zip(*records.values(), strict=True):
        require(
            canonical(a.science["inputs"]) == canonical(b.science["inputs"]), "same weighted inputs"
        )
        for key, left in a.science["bands"].items():
            right = b.science["bands"][key]
            require(
                left["state"] == right["state"] and left["no_fit"] == right["no_fit"], "same model"
            )
    return records, totals, binaries


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--grids", action="store_true")
    cli.add_argument("--refit", action="store_true")
    cli.add_argument("--objective", choices=study.OBJECTIVES)
    cli.add_argument("--shard", type=int)
    cli.add_argument("--sha")
    args = cli.parse_args()
    if args.objective:
        if args.git:
            source_check()
        batch = read(args.objective, args.shard, args.sha)
        print(dict(check_batch(batch, grids=args.grids, all_ties=args.refit)))
    else:
        _, stats, artifacts = all_records(git=args.git, grids=args.grids, all_ties=args.refit)
        print(json.dumps(dict(stats=stats, binaries=artifacts), indent=2))
