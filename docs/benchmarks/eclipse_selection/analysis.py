"""Compare decisions and cost with and without the three variability cuts."""

import csv
import io

import numpy as np

from docs.benchmarks import phase_coverage
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_selection import phases, signals, study
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.eclipse_selection.sample import HERE, SEED, K
from docs.benchmarks.eclipse_selection.signals import CASES, DEPTH, GROUPS

CLOCKS = ("wall", "cpu")
COVERAGE = ("0–4", "5–9", "10+")
STRATEGIES = ("screen", "all", "extra")
INJECTIONS = tuple(k for k in DEPTH if k != "limit4")


def group_index(n):
    return 0 if n < 5 else 1 if n < 10 else 2


def cuts(info):
    """How far through the ordered preselection does this exact trial series get?"""
    if not info["eligible"]:
        return -1
    pre = info["pre"]
    tests = (pre["variance_ratio"] >= 1.5, pre["skew"] > 0, pre["faint"] >= 5)
    require(pre["accepted"] == all(tests), "preselection")
    return tests.index(False) if False in tests else len(tests)


def rejection(fit):
    if fit is None:
        return None
    failed = []
    if fit["duration"] > fit["days"] / 2:
        failed.append("duration")
    if min(abs(fit["days"] - p) for p in (0.02, 0.1)) <= 0.0005:
        failed.append("veto")
    if fit["in_transit"] < 5:
        failed.append("membership")
    require(fit["accepted"] == (not failed), "fitted selection")
    return " ".join(failed)


def chosen(science):
    decision = science["decision"]
    if decision is None:
        return {}
    return science["bands"][decision["selected"]]["candidate"]


def evaluate(decision, phase):
    """The first peak alone can establish recovery. A later test never rescues it."""
    if not decision:
        return False, False
    hit = decision["post"] and decision.get("direct", True)
    require(decision.get("recovered", hit) == hit, "first maximum recovery")
    return hit, hit and phase.get("supported", False)


def clocks(pair):
    """Retain every component of each measured interval. Ineligible cases have no costs."""
    out = {}
    for v in pair.block["visits"]:
        arm = v["arm"]
        out[arm + "_kib"] = v["kib"]
        for pos, clock in enumerate(CLOCKS):
            samples = [b[k][pos] for b in v["clocks"].values() for k in ("grid", "search")]
            out[f"{arm}_{clock}_ns"] = sum(samples) if samples else None
    return out


def band_records(pair):
    measurements = {v["arm"]: v["clocks"] for v in pair.block["visits"]}
    for label in study.BANDS:
        bands = pair.block["science"]["bands"]
        if label not in bands:
            continue
        record = bands[label]
        missing = record.get("no_fit", [])
        delegated = measurements["rust"][label]["route"] == bridge.DELEGATED
        require(delegated == bool(missing), "reason for fallback")
        require(not delegated or pair.supplemental, "original route")
        ties = record["ties"]
        result = dict(
            index=pair.index,
            case=pair.case,
            job=pair.job,
            model=pair.model,
            supplemental=pair.supplemental,
            band=label,
            periods=record["sizes"][1],
            widths=record["sizes"][2],
            no_fit=len(missing),
            route="Astropy" if delegated else "Rust",
            maxima=len(ties) if isinstance(ties, list) else ties["count"],
            first=record["winner"],
            power=record["peak"],
            df=record["df"],
        )
        for arm in study.ARMS:
            for step in ("grid", "search"):
                for j, metric in enumerate(CLOCKS):
                    result[f"{arm}_{step}_{metric}_ns"] = measurements[arm][label][step][j]
        yield result


def describe(pair, raw, later):
    i, case = pair.index, pair.case
    science = pair.block["science"]
    inputs = science["inputs"]
    info = inputs["info"]
    assigned = signals.assign(i, raw)
    synthetic = case in DEPTH
    require((assigned._asdict() if synthetic else None) == inputs["injection"], "ephemeris")
    validation = signals.prepare(later, i, case, assigned, later=True)
    follow = validation.info
    fit = chosen(science)
    decision = science["decision"] or {}
    require(info["eligible"] == bool(fit), "fit requirement")
    phase = {}
    limit = dict(possible=False, floor=None, fraction=None, reason="window")
    if fit and follow["eligible"]:
        phase = phases.prediction(validation.time, -validation.flux, fit)
        limit = phase_coverage.diagnostic(validation.time, fit, phase, divisor=20 * K)
    hit, confirmed = evaluate(decision, phase)
    pre = info.get("pre", {})
    rank = cuts(info)
    fraction = phase.get("fraction", [None, None])
    bands = list(band_records(pair))
    return dict(
        index=i,
        source=inputs["name"],
        case=case,
        job=pair.job,
        supplemental=pair.supplemental,
        start_hjd=assigned.origin,
        n=info["n"],
        flagged=info["flagged"],
        affected=info["affected"],
        partial=info["partial"],
        lost=info["lost"],
        eligible=info["eligible"],
        eligible_later=follow["eligible"],
        later=follow.get("n", follow["original"]),
        affected_later=follow.get("affected"),
        partial_later=follow.get("partial"),
        lost_later=follow.get("lost"),
        band=assigned.band if synthetic else None,
        seconds=assigned.seconds if synthetic else None,
        injected_days=assigned.period if synthetic else None,
        injected_center=assigned.center if synthetic else None,
        depth_mag=DEPTH[case] * assigned.scale if synthetic else None,
        variance_ratio=pre.get("variance_ratio"),
        skew=pre.get("skew"),
        faint=pre.get("faint"),
        gates=rank,
        passes=rank == 3,
        selected=decision.get("selected"),
        days=fit.get("days"),
        duration=fit.get("duration"),
        center=fit.get("center"),
        depth=fit.get("depth"),
        in_transit=fit.get("in_transit"),
        maxima=decision.get("maxima"),
        steps=decision.get("steps"),
        direct=decision.get("direct"),
        closest_steps=decision.get("closest_tied_steps"),
        half_steps=decision.get("half_period_steps"),
        double_steps=decision.get("double_period_steps"),
        rejected=rejection(fit or None),
        post=decision.get("post"),
        phase_inside=phase.get("inside"),
        phase_sum=phase.get("centered"),
        phase_tail=phase.get("tail"),
        phase_num=fraction[0],
        phase_den=fraction[1],
        phase_support=phase.get("supported"),
        **phase_coverage.columns(limit),
        hit=hit,
        confirmed=confirmed,
        periods=sum(b["periods"] for b in bands),
        no_fit=sum(b["no_fit"] for b in bands),
        delegated=sum(b["route"] == "Astropy" for b in bands),
        **clocks(pair),
    )


def panel(pairs):
    early, late = signals.load(), signals.load(HERE / "later.csv.xz")
    names = signals.sources()
    result = []
    for pair in pairs:
        name = names[pair.index]
        require(name == pair.block["science"]["inputs"]["name"], "photometry")
        result.append(describe(pair, early[name], late.get(name, [])))
    return result


def draws(rows):
    require([r["index"] for r in rows] == list(range(K)), "complete sample")
    random = np.random.default_rng(SEED)
    blocks = []
    for band, seconds in GROUPS:
        ids = [r["index"] for r in rows if (r["band"], r["seconds"]) == (band, seconds)]
        require(len(ids) == K // len(GROUPS), "balanced strata")
        blocks.append(random.choice(ids, size=(10000, len(ids))))
    return np.concatenate(blocks, axis=1)


def gain(rows, samples):
    """Joint source resampling. An ineligible signal contributes zero, never a deletion."""
    extra = np.array([int(r["hit"] and not r["passes"]) for r in rows])
    lo, hi = np.percentile(extra[samples].mean(axis=1), (2.5, 97.5), method="linear")
    return dict(rate=float(extra.mean()), low=float(lo), high=float(hi))


def totals(rows):
    costs = {
        key: sum(r[key] for r in rows)
        for key in (f"{a}_{m}_ns" for a in study.ARMS for m in CLOCKS)
    }
    peaks = {a + "_kib": max((r[a + "_kib"] for r in rows), default=None) for a in study.ARMS}
    return dict(
        searches=len(rows),
        periods=sum(r["periods"] for r in rows),
        peaks=sum(bool(r["post"]) for r in rows),
        raw=sum(bool(r["direct"]) for r in rows),
        hits=sum(r["hit"] for r in rows),
        confirmed=sum(r["confirmed"] for r in rows),
        delegated=sum(r["delegated"] for r in rows),
        **costs,
        **peaks,
    )


def strategies(rows):
    all_rows = [r for r in rows if r["eligible"]]
    return {
        "screen": totals([r for r in all_rows if r["passes"]]),
        "all": totals(all_rows),
        "extra": totals([r for r in all_rows if not r["passes"]]),
    }


def counts(rows):
    """The denominators here include any curve removed by the hard magnitude cut."""
    return dict(
        n=len(rows),
        passes=sum(r["passes"] for r in rows),
        raw=sum(bool(r["direct"]) for r in rows),
        hits=sum(r["hit"] for r in rows),
        screened=sum(r["hit"] and r["passes"] for r in rows),
        extra=sum(r["hit"] and not r["passes"] for r in rows),
        confirmed=sum(r["confirmed"] for r in rows),
    )


def strata(rows):
    results = {}
    for band, seconds in GROUPS:
        selected = [r for r in rows if r["band"] == band and r["seconds"] == seconds]
        results[f"{band} {seconds} s"] = counts(selected)
    for j, name in enumerate(COVERAGE):
        results[name] = counts([r for r in rows if group_index(r["affected"]) == j])
    return results


def outcome(rows, samples):
    out = dict(
        gates=[sum(r["gates"] >= n for r in rows) for n in range(4)],
        strategies=strategies(rows),
        lost=sum(r["lost"] for r in rows),
        lost_later=sum(r["lost_later"] or 0 for r in rows),
        tied=sum((r["maxima"] or 0) > 1 for r in rows),
        no_fit=sum(r["no_fit"] for r in rows),
        rejections={
            k: sum(k in (r["rejected"] or "").split() for r in rows)
            for k in ("duration", "veto", "membership")
        },
    )
    if rows[0]["case"] in DEPTH:
        out.update(
            gain=gain(rows, samples),
            strata=strata(rows),
            tied_only=sum(
                r["eligible"] and not r["direct"] and r["closest_steps"] <= 1 for r in rows
            ),
            half=sum(r["eligible"] and r["half_steps"] <= 1 for r in rows),
            double=sum(r["eligible"] and r["double_steps"] <= 1 for r in rows),
        )
    return out


def deltas(base, limited):
    """Compare labels on the same 64 stars, allowing a change in either direction."""
    require([r["index"] for r in base] == [r["index"] for r in limited], "different sources")

    def labels(row):
        return {
            "eligible": row["eligible"],
            "passes": row["passes"],
            "hit": row["hit"],
            "screened": row["passes"] and row["hit"],
            "confirmed": row["confirmed"],
        }

    changes = {key: dict(gained=[], lost=[]) for key in labels(base[0])}
    for before, after in zip(base, limited, strict=True):
        original, current = labels(before), labels(after)
        for key, item in changes.items():
            if original[key] != current[key]:
                item["gained" if current[key] else "lost"].append(before["index"])
    return changes


def split(rows):
    require(
        [(r["index"], r["case"]) for r in rows] == [(i, c) for i in range(K) for c in CASES],
        "complete ordered sample",
    )
    cohorts = {case: [r for r in rows if r["case"] == case] for case in CASES}
    for block in zip(*cohorts.values(), strict=True):
        require(len({r["source"] for r in block}) == 1, "paired stars")
        require(block[0]["passes"] == block[1]["passes"], "shuffled cuts")
        for k in ("band", "seconds", "injected_days", "injected_center", "affected", "partial"):
            require(len({r[k] for r in block if r["case"] in DEPTH}) == 1, "injection geometry")
    return cohorts


def summarize(rows):
    cohorts = split(rows)
    samples = draws(cohorts["depth2"])
    return dict(
        cases={k: outcome(v, samples) for k, v in cohorts.items()},
        sensitivity=deltas(cohorts["depth4"], cohorts["limit4"]),
    )


def to_csv(rows):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()
