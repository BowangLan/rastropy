"""Compare complete first-peak solutions across weight choices, holding the objective fixed."""

import csv
import io

from docs.benchmarks.bls_objective import analysis as base
from docs.benchmarks.bls_objective import binaries, fold
from docs.benchmarks.bls_objective import verify as unweighted
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.weighted_bls import audit, study, verify

SCORES = study.OBJECTIVES
LABELS = dict(zip(SCORES, base.LABELS, strict=True))
NAMES = ("Equal weights", "Reported errors")
MEASURED = {k: "weighted_" + k for k in SCORES}
KEYS = (*SCORES, *MEASURED.values())


def pair(key):
    return key, MEASURED[key]


def check_common(record, prior, info):
    science = record.science
    require(record.index == info["index"] and record.objective in SCORES, "target")
    require(science["inputs"]["name"] == info["name"], "target name")
    require(canonical(science["inputs"]) == canonical(info), "photometry and errors")
    if record.objective == "likelihood":
        require(prior["name"] == info["name"], "unweighted target")
        require(prior["initial"] == info["info"]["pre"], "same screen")
    else:
        same = {k: value for k, value in info.items() if k != "dy"}
        require(canonical(prior["inputs"]) == canonical(same), "unweighted input")
    require(set(science["bands"]) == set(prior["bands"]) == set(study.BANDS), "matching bands")
    for key, b in science["bands"].items():
        require(b["objective"] == prior["bands"][key]["objective"] == record.objective, "objective")
    verify.common(science, prior)


def audit_star(series, doc, weighted):
    """Record both band winners, including the band that loses the global comparison."""
    return {key: audit.check(series, doc["bands"][key], weighted) for key in study.BANDS}


def systems(records, reference):
    require(set(records) == set(SCORES), "weighted sample")
    baseline = base.systems(reference)
    rows = []
    for i, (old, ref, like, snr) in enumerate(
        zip(baseline, reference, *[records[k] for k in SCORES], strict=True)
    ):
        t, info = study.prepare(i, False)
        require(old["index"] == i == ref.index and info["name"] == old["name"], "paired source")
        require(len(t.time) == old["n"] and t.info["pre"]["accepted"] == old["pre"], "same cuts")
        row = {k: v for k, v in old.items() if k not in ("job", "model", "costs")}
        row["measurement"] = {}
        row["windows"] = {}
        previous = (verify.original(i)["science"], ref.science)
        for score, current, prior in zip(SCORES, (like, snr), previous, strict=True):
            require(score == current.objective, "objective order")
            check_common(current, prior, info)
            unweighted_fit = row[score]
            new = base.known_result(current.science, row["table"])
            row[MEASURED[score]] = new
            require(
                {k: v["period"] for k, v in new["labels"].items()}
                == {k: v["period"] for k, v in unweighted_fit["labels"].items()},
                "published labels",
            )
            row["measurement"][score] = dict(
                job=current.job, model=current.model, costs=base.times(current)
            )
            row["windows"][score] = audit_star(t, prior, False)
            row["windows"][MEASURED[score]] = audit_star(t, current.science, True)
        rows.append(row)
    require(len(rows) == 33 and sum(r["n"] for r in rows) == 20879, "binary set")
    require(sum(r["periods"] for r in rows) == 428950215, "full grid")
    return rows


def compare(rows):
    stats = {}
    for score in SCORES:
        keys = pair(score)
        hits = {}
        for k in keys:
            sample = [dict(table=r["table"], pre=r["pre"], **r[k]) for r in rows]
            hits[k] = base.published.science(sample)
        counts, changes = binaries.transitions(rows, keys)
        costs = base.timing.summary([r["measurement"][score]["costs"] for r in rows])
        stats[score] = dict(labels=hits, change=counts, changes=changes, timing=costs)
    return stats


def windows(stars):
    rows = []
    for r in stars:
        for weighted in (False, True):
            for score in SCORES:
                k = pair(score)[weighted]
                for band, box in r["windows"][k].items():
                    rows.append(
                        dict(
                            index=r["index"],
                            name=r["name"],
                            objective=score,
                            weighted=weighted,
                            band=band,
                            global_peak=band == r[k]["selected"],
                            **{
                                v: " ".join(map(str, n)) if isinstance(n, list) else n
                                for v, n in box.items()
                            },
                        )
                    )
    return rows


def periods(stars):
    """Retain the original CSV schema and label choices, with one extra weight column."""
    rows = []
    for weighted in (False, True):
        sample = [{**r, **{s: r[pair(s)[weighted]] for s in SCORES}} for r in stars]
        records = csv.DictReader(io.StringIO(base.stars_csv(sample)))
        rows.extend(dict(weighted=weighted, **r) for r in records)
    return base.table(rows)


def visits(records):
    rows = []
    for key in SCORES:
        events = csv.DictReader(io.StringIO(base.visits_csv(records[key], [])))
        rows.extend(dict(objective=key, **v) for v in events)
    return base.table(rows)


def curves(stars):
    result = []
    for r in stars:
        t, _ = study.prepare(r["index"], False)
        fits = [r[k] for k in KEYS]
        row = {
            k: r[k]
            for k in ("index", "n", "name", "periods", "period", "primary", "table", "pre", "ref")
        }
        details = []
        for k, fit in zip(KEYS, fits, strict=True):
            box = r["windows"][k][fit["selected"]]
            require(box["mask"] == fit["mask"] and box["in_transit"] == fit["in_transit"], "mask")
            details.append(
                dict(
                    **{v: fit[v] for v in fold.PLOT},
                    box=dict(
                        n=box["binned"],
                        only_bin=box["bins_only"],
                        only_mask=box["mask_only"],
                        residual=box["residual"],
                    ),
                )
            )
        result.append(dict(row, fits=details, curve=fold.pack(t, fits)))
    return result


def load(*, git=False, grids=False, refit=False):
    ref, earlier = unweighted.known_records(git=git, grids=grids, refit=refit)
    docs, totals, engines = verify.all_records(git=git, grids=grids, all_ties=refit)
    stars = systems(docs, ref)
    return stars, dict(weighted=totals, reference=earlier, engines=engines), docs
