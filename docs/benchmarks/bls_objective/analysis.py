"""Compare scores on the same stars and implementations on the same SNR workload."""

import csv
import io

import numpy as np

from docs.benchmarks.bls_objective import study, verify
from docs.benchmarks.bls_screen import analysis as timing
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.eclipse_selection import analysis as field
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.keller_sample import analysis as published

SEED = 3_822_026
SCORES = ("likelihood", "snr")
LABELS = ("Likelihood", "Depth SNR")
SAME = (
    "index",
    "source",
    "case",
    "start_hjd",
    "n",
    "flagged",
    "affected",
    "partial",
    "lost",
    "eligible",
    "eligible_later",
    "later",
    "affected_later",
    "partial_later",
    "lost_later",
    "band",
    "seconds",
    "injected_days",
    "injected_center",
    "depth_mag",
    "variance_ratio",
    "skew",
    "faint",
    "gates",
    "passes",
    "periods",
    "no_fit",
    "delegated",
)
SCIENTIFIC = (
    "selected",
    "days",
    "duration",
    "center",
    "depth",
    "in_transit",
    "maxima",
    "steps",
    "direct",
    "closest_steps",
    "half_steps",
    "double_steps",
    "rejected",
    "post",
    "phase_inside",
    "phase_sum",
    "phase_tail",
    "phase_num",
    "phase_den",
    "phase_support",
    "minimum_tail",
    "minimum_numerator",
    "minimum_denominator",
    "threshold_attainable",
    "limit_reason",
    "hit",
    "confirmed",
)


def times(record):
    require(record.case == "known", "timing sample")
    visits = {v["arm"]: v for v in record.visits}
    require(set(visits) == set(study.timing.ARMS), "two visits per solver")
    metrics, stages = {}, {}
    for pos, clock in enumerate(published.CLOCKS):
        stages[clock] = {a: timing.components(v["clocks"], pos) for a, v in visits.items()}
        metrics[clock] = {a: sum(c.values()) for a, c in stages[clock].items()}
    return dict(
        index=record.index,
        stages=stages,
        **metrics,
        mib={a: v["kib"] / 1024 for a, v in visits.items()},
    )


def known_result(science, table):
    decision = science["decision"]
    bands = science["bands"]
    selected = decision["selected"]
    best = bands[selected]
    fit = best["candidate"]
    labels = decision["labels"]
    ref = "burdge" if table == "A4" else "keller"
    label = labels[ref]
    tied = [k for k in bands if bands[k]["peak"] == best["peak"]]
    return dict(
        labels=labels,
        ref=ref,
        selected=selected,
        candidate=fit,
        days=fit["days"],
        duration=fit["duration"],
        center=fit["center"],
        depth=fit["depth"],
        in_transit=fit["in_transit"],
        post=fit["accepted"],
        df=best["df"],
        maxima=sum(len(study.ties.indices(bands[k])) for k in tied),
        mask=best["sha256"]["mask"],
        direct=label["direct"],
        steps=label["steps"][0],
        closest_steps=label["closest_equal"][0],
        rejected=field.rejection(fit),
        hit=label["direct"],
    )


def systems(records):
    rows = []
    for index, (record, table) in enumerate(zip(records, published.catalog(), strict=True)):
        old = verify.binary(index)["science"]
        info = record.science["inputs"]
        require(record.index == index and info["name"] == table["name"], "known binary")
        base = known_result(old, table["table"])
        new = known_result(record.science, table["table"])
        require(
            {k: x["period"] for k, x in base["labels"].items()}
            == {k: x["period"] for k, x in new["labels"].items()},
            "same published labels",
        )
        ref = base["ref"]
        period = base["labels"][ref]["period"]
        cuts = info["info"]["pre"]
        rows.append(
            dict(
                index=index,
                name=info["name"],
                table=table["table"],
                n=cuts["epochs"],
                ref=ref,
                period=period,
                pre=cuts["accepted"],
                primary=table["table"] == "1" and 0.004 <= period <= 0.1,
                job=record.job,
                model=record.model,
                periods=sum(r["sizes"][1] for r in record.science["bands"].values()),
                likelihood=base,
                snr=new,
                costs=times(record),
            )
        )
    require(sum(r["primary"] for r in rows) == 15, "in-range Table 1")
    require(sum(r["n"] for r in rows) == 20_879, "original measurements")
    return rows


def population(records, original):
    """Prepare the same later tests and classifications as in the likelihood study."""
    old, new = [], []
    for record in records:
        old.append(original[record.index, record.case])
        # The field statistic includes grid and search only, as predeclared.
        visits = [
            dict(v, clocks={k: c for k, c in v["clocks"].items() if k != "read"})
            for v in record.visits
        ]
        block = dict(science=record.science, visits=visits)
        new.append(
            verify.prior.Pair(record.index, record.case, record.job, record.model, True, block)
        )
    expected = [(i, c) for i in range(64) for c in signals.CASES]
    require([(r.index, r.case) for r in records] == expected, "Gaia order")
    rows = []
    for a, b, o, r in zip(field.panel(old), field.panel(new), old, new, strict=True):
        common = {k: a[k] for k in SAME}
        require(canonical(common) == canonical({k: b[k] for k in SAME}), "input pairing")
        row = dict(**common, job=r.job, model=r.model)
        for key, values, pair in zip(SCORES, (a, b), (o, r), strict=True):
            data = {k: values[k] for k in SCIENTIFIC}
            band = values["selected"]
            winner = pair.block["science"]["bands"][band] if band else None
            data["mask"] = winner["sha256"]["mask"] if winner else None
            data["df"] = winner["df"] if winner else None
            row[key] = data
        rows.append(row)
    require(sum(r["later"] for r in rows if r["case"] == "observed") == 54_190, "later sample")
    return rows


def transitions(left, right, draws=None):
    """Four disjoint outcomes. Reuse the very same source indexes on both sides."""
    a, b = np.asarray(left, dtype=bool), np.asarray(right, dtype=bool)
    require(a.shape == b.shape and a.ndim == 1 and len(a), "paired outcomes")
    delta = b.astype(int) - a.astype(int)
    counts = dict(
        n=len(a),
        likelihood=int(a.sum()),
        snr=int(b.sum()),
        retained=int((a & b).sum()),
        gained=int((~a & b).sum()),
        lost=int((a & ~b).sum()),
        missed=int((~a & ~b).sum()),
        points=100 * int(delta.sum()) / len(a),
    )
    require(
        counts["gained"] - counts["lost"] == counts["snr"] - counts["likelihood"], "paired change"
    )
    if draws is not None:
        require(draws.shape == (10_000, len(a)), "resampling plan")
        values = 100 * delta[draws].sum(axis=1) / len(a)
        counts["interval"] = np.percentile(values, [2.5, 97.5], method="linear").tolist()
    return counts


def outcome(rows, *, screen=False, draws=None):
    selected = [r["eligible"] and (not screen or r["passes"]) for r in rows]
    hits, supported, diagnostics = [], [], {}
    for key in SCORES:
        fits = [r[key] for r, run in zip(rows, selected, strict=True) if run]
        hits.append([bool(run and r[key]["hit"]) for r, run in zip(rows, selected, strict=True)])
        supported.append(
            [bool(run and r[key]["confirmed"]) for r, run in zip(rows, selected, strict=True)]
        )
        diagnostics[key] = dict(
            post=sum(v["post"] for v in fits),
            long=sum("duration" in v["rejected"] for v in fits),
            veto=sum("veto" in v["rejected"] for v in fits),
            sparse=sum("membership" in v["rejected"] for v in fits),
            other=sum(bool(v["rejected"]) and "duration" not in v["rejected"] for v in fits),
            direct=sum(v["direct"] is True for v in fits),
            tied=sum(
                v["closest_steps"] is not None and v["closest_steps"] <= 1 and not v["direct"]
                for v in fits
            ),
            half=sum(v["half_steps"] is not None and v["half_steps"] <= 1 for v in fits),
            double=sum(v["double_steps"] is not None and v["double_steps"] <= 1 for v in fits),
            attainable=sum(v["hit"] and v["threshold_attainable"] for v in fits),
        )
    return dict(
        counts=transitions(*hits, draws),
        supported=transitions(*supported),
        considered=sum(selected),
        diagnostics=diagnostics,
        masks_changed=sum(
            r["snr"]["mask"] != r["likelihood"]["mask"]
            for r, run in zip(rows, selected, strict=True)
            if run
        ),
    )


def classify(rows):
    draws = np.random.default_rng(SEED).integers(0, 64, (10_000, 64))
    results = {}
    for case in signals.CASES:
        sample = [r for r in rows if r["case"] == case]
        require([r["index"] for r in sample] == list(range(64)), "position order")
        results[case] = dict(
            all=outcome(sample, draws=draws),
            screen=outcome(sample, screen=True, draws=draws),
        )
        if case == "depth4":
            for band in ("short", "long"):
                part = [r for r in sample if r["band"] == band]
                require(len(part) == 32, "assigned band")
                results[case][band] = outcome(part)
    return results


def compare_known(stars):
    known = {}
    for key in SCORES:
        data = [dict(table=r["table"], pre=r["pre"], **r[key]) for r in stars]
        known[key] = published.science(data)
    sample = [r for r in stars if r["primary"]]
    change = transitions(*([r[k]["direct"] for r in sample] for k in SCORES))
    return dict(
        known=known,
        labels=change,
        timing=timing.summary([r["costs"] for r in stars]),
    )


def compare(stars, gaia):
    return dict(compare_known(stars), field=classify(gaia))


def table(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def visits_csv(known, gaia):
    """Use one row per interpreter. Keep total search, measurement and dispatch together."""
    rows = []
    for r in (*known, *gaia):
        for pos, v in enumerate(r.visits):
            item = dict(
                group="known" if r.case == "known" else "gaia",
                job=r.job,
                model=r.model,
                index=r.index,
                source=r.science["inputs"]["name"],
                case=r.case,
                order=pos,
                arm=v["arm"],
                pid=v["pid"],
                rss_kib=v["kib"],
                outcome=v["outcome"],
            )
            for b in study.app.BANDS:
                value = v["clocks"].get(b)
                item[b + "_route"] = (
                    (
                        "stock"
                        if value["route"] is None
                        else "native"
                        if value["route"] == study.bridge.NATIVE
                        else "delegated"
                    )
                    if value
                    else "ineligible"
                )
            for k, clock in enumerate(published.CLOCKS):
                suffix = "_" + clock + "_ns"
                clocks = v["clocks"]
                item["read" + suffix] = clocks["read"][k]
                parts = []
                for b in study.app.BANDS:
                    for op in ("grid", "search"):
                        d = clocks[b][op][k] if b in clocks else None
                        item[f"{b}_{op}{suffix}"] = d
                        if d is not None:
                            parts.append(d)
                t = sum(parts) + (clocks["read"][k] if r.case == "known" else 0)
                item["measured" + suffix] = t if parts else None
            rows.append(item)
    return table(rows)


def stars_csv(stars):
    result = []
    for r in stars:
        for key in SCORES:
            s = r[key]
            for ref, v in s["labels"].items():
                result.append(
                    dict(
                        target=r["index"],
                        name=r["name"],
                        table=r["table"],
                        objective=key,
                        label=ref,
                        primary=r["primary"] and ref == "keller",
                        preferred=ref == r["ref"],
                        published_days=v["period"],
                        pre=r["pre"],
                        periods=r["periods"],
                        band=s["selected"],
                        df=s["df"],
                        maxima=s["maxima"],
                        **s["candidate"],
                        rejected=s["rejected"],
                        mask=s["mask"],
                        steps=v["steps"][0],
                        half_steps=v["steps"][1],
                        quarter_steps=v["steps"][2],
                        closest_steps=v["closest_equal"][0],
                        closest_half=v["closest_equal"][1],
                        closest_quarter=v["closest_equal"][2],
                        direct=v["direct"],
                    )
                )
    return table(result)


def field_csv(rows):
    return table(
        [{**{k: r[k] for k in SAME}, "objective": key, **r[key]} for r in rows for key in SCORES]
    )


def costs(rows):
    out = {}
    for case in (*signals.CASES, "combined"):
        sample = [r for r in rows if case == "combined" or r.case == case]
        out[case] = {}
        for arm in ("stock", "rust"):
            visits = [v for r in sample for v in r.visits if v["arm"] == arm]
            times = {
                key: sum(
                    v["clocks"][b][k][pos]
                    for v in visits
                    for b in study.app.BANDS
                    if b in v["clocks"]
                    for k in ("grid", "search")
                )
                / 1e9
                for pos, key in enumerate(published.CLOCKS)
            }
            out[case][arm] = dict(
                **times,
                mib=max(v["kib"] for v in visits) / 1024,
                visits=len(visits),
                eligible=sum(len(v["clocks"]) == 3 for v in visits),
            )
    return out
