"""Keep the selection, first-peak, tie and later-support criteria distinct."""

import csv
import io
from collections import Counter

import numpy as np

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_resolution import later, study, verify
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.keller_sample import archive
from docs.benchmarks.keller_sample.analysis import cut_reasons
from docs.benchmarks.keller_sample.scoring import labels

ARMS = study.ARMS
CLOCKS = ("wall", "cpu")
MINUTE = 60_000_000_000
DENSITIES = tuple(study.app.SLOTS)


def peaks(records, q, truth):
    """Interleave all maximizing subsets by band and increasing frequency."""
    slots = study.app.SLOTS[q]
    groups = [(b, s, records[f"{b}{s}"]["fit"]) for b in study.app.BANDS for s in slots]
    maximum = max(v["peak"] for _, _, v in groups)
    items = []
    for b, s, part in groups:
        if part["peak"] != maximum:
            continue
        for row in part["ties"]:
            ix = 4 * row["index"] + s
            delta = abs(1.0 / row["days"] - 1.0 / truth)
            items.append(
                dict(
                    band=b,
                    slot=s,
                    quarter_index=ix,
                    frequency_index=ix // (4 // q),
                    df=part["df"],
                    steps=delta / part["df"],
                    days=row["days"],
                    mask=row["mask"],
                )
            )
    items.sort(key=lambda row: (row["band"] == "long", row["quarter_index"]))
    first = items[0]
    part = records[f"{first['band']}{first['slot']}"]["fit"]
    candidate = part["candidate"]
    require(
        first["days"] == candidate["days"] and first["mask"] == part["sha256"]["mask"],
        "merge order",
    )
    check = study.app.winner({f"{b}{s}": g["candidate"] for b, s, g in groups}, slots)
    require(
        check["fit"] == candidate
        and check["quarter_index"] == first["quarter_index"]
        and check["band"] == first["band"],
        "first candidate",
    )
    nearest = min(items, key=lambda row: row["steps"])
    return dict(
        first=first,
        closest=nearest,
        peak=candidate,
        ties=len(items),
        masks=len({r["mask"] for r in items}),
        match=first["steps"] <= 1,
        strict=first["steps"] * q <= 1,
        any_match=nearest["steps"] <= 1,
        any_strict=nearest["steps"] * q <= 1,
        trials=sum(v["sizes"][1] for _, _, v in groups),
    )


def classification(doc, target, early, late, status):
    name = target["name"]
    label = "burdge" if target["table"] == "A4" else "keller"
    truth = labels(name)[label]
    keep = target["table"] == "1" and 0.004 <= truth <= 0.1
    require(doc["name"] == name and doc["initial"]["epochs"] == len(early), "binary")
    origin = float(early[0]["hjd"])
    t, y = later.aligned(late, origin) if status == "eligible" else (np.arange(len(late)), None)
    fits = {}
    for q in DENSITIES:
        fit = peaks(doc["records"], q, truth)
        c = fit["peak"]
        phase = later.assess(t, y, c, status)
        validated = phase["supported"]
        fits[q] = dict(
            **fit,
            phase=phase,
            limit=phase_coverage.diagnostic(t, c, phase),
            supported=validated,
            post=c["accepted"],
            cuts=cut_reasons(doc["initial"], c),
            passed=c["accepted"] and doc["initial"]["accepted"],
            changed_mask=bool(q != 1 and fit["first"]["mask"] != fits[1]["first"]["mask"]),
            changed_period=bool(q != 1 and c["days"] != fits[1]["peak"]["days"]),
        )
    for a, b in ((1, 2), (2, 4)):
        require(fits[a]["peak"]["power"] <= fits[b]["peak"]["power"], "nested peak")
    return dict(
        index=doc["index"],
        name=name,
        table=target["table"],
        reference=label,
        subset=keep,
        truth=truth,
        n=len(early),
        n_later=len(late),
        origin=origin,
        initial=doc["initial"]["accepted"],
        fits=fits,
    )


def counts(panel, q):
    fits = [r["fits"][q] for r in panel]
    return dict(
        n=len(fits),
        trials=sum(f["trials"] for f in fits),
        pre=sum(r["initial"] for r in panel),
        **{
            k: sum(f[k] for f in fits)
            for k in (
                "match",
                "strict",
                "any_match",
                "any_strict",
                "post",
                "passed",
                "supported",
                "changed_mask",
                "changed_period",
            )
        },
        tie_only=sum(f["any_match"] and not f["match"] for f in fits),
        changed_at_equal_power=sum(
            f["changed_mask"] and f["peak"]["power"] == r["fits"][1]["peak"]["power"]
            for r, f in zip(panel, fits, strict=True)
        ),
        supported_post=sum(f["supported"] and f["post"] for f in fits),
        supported_selected=sum(f["supported"] and f["passed"] for f in fits),
        supported_match=sum(f["supported"] and f["match"] for f in fits),
        supported_post_match=sum(f["supported"] and f["post"] and f["match"] for f in fits),
        reasons=dict(Counter(f["phase"]["reason"] for f in fits)),
        limits=dict(Counter(f["limit"]["reason"] for f in fits)),
    )


def changes(panel, q, field):
    return dict(
        gained=[r["name"] for r in panel if r["fits"][q][field] and not r["fits"][1][field]],
        lost=[r["name"] for r in panel if r["fits"][1][field] and not r["fits"][q][field]],
    )


def science(rows):
    require(len(rows) == 33 and [r["name"] for r in rows] == list(study.TARGETS), "study sample")
    panels = {"primary": [r for r in rows if r["subset"]], "all": rows}
    require(len(panels["primary"]) == 15, "Keller Table 1")
    result = {}
    for key, panel in panels.items():
        result[key] = {
            q: dict(
                **counts(panel, q),
                changes={
                    k: changes(panel, q, k) for k in ("match", "strict", "any_match", "supported")
                },
            )
            for q in DENSITIES
        }
    for q in DENSITIES:
        require(result["all"][q]["trials"] == sum(study.TOTALS[q]), "trial counts")
    start = result["primary"][1]
    require(start["match"] == 5 and start["tie_only"] == 4, "original detections")
    return result


def timings(doc):
    measured = {}
    for visit in doc["visits"]:
        times = {}
        for pos, clock in enumerate(CLOCKS):
            items = visit["subsets"]
            parts = {
                "read": visit["read"][pos],
                "select": visit["select"][pos],
                "grid": sum(v["grid"][pos] for v in items.values()),
            }
            for band in study.app.BANDS:
                parts[band] = sum(v["search"][pos] for k, v in items.items() if k.startswith(band))
            times[clock] = dict(**parts, total=sum(parts.values()))
        measured[visit["arm"]] = dict(
            **times, kib=visit["peak_kib"], pid=visit["pid"], calls=len(visit["subsets"])
        )
    require(set(measured) == set(study.ALL), "timed arms and validation")
    return measured


def interval(center, draws):
    bounds = np.percentile(draws, [2.5, 97.5], method="linear")
    return [float(center), float(bounds[0]), float(bounds[1])]


def verdict(delta, repeat, controls):
    if not all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in controls.values()):
        return "Withheld"
    if delta[0] > 0 and delta[1] > 0 and repeat >= 0:
        return "Fits"
    if delta[0] < 0 and delta[2] < 0 and repeat < 0:
        return "Exceeds"
    return "Inconclusive"


def budget(rows, clock):
    require(len(rows) == 33 and [r["index"] for r in rows] == list(range(33)), "all 33 stars")
    groups = np.array(
        [[r["methods"][a][clock]["total"] for a in ARMS] for r in rows], dtype=np.int64
    )
    require(np.all(groups > 0), "positive costs")
    # Each partition contains indices i, i + 11 and i + 22. Never resample the arms separately.
    k = study.PARTS
    matrix = groups.reshape((3, k, len(ARMS))).sum(axis=0)
    rng = np.random.default_rng(study.SEED)
    draws = matrix[rng.integers(k, size=(10_000, k))].sum(axis=1)
    samples = {a: draws[:, i] for i, a in enumerate(ARMS)}
    total = {a: int(v) for a, v in zip(ARMS, matrix.sum(axis=0), strict=True)}
    controls = {
        a: interval(total[a] / total[b], samples[a] / samples[b])
        for a, b in (("stock", "control"), ("rust", "repeat"))
    }
    saved = interval(
        (total["stock"] - total["rust"]) / MINUTE, (samples["stock"] - samples["rust"]) / MINUTE
    )
    repeat = (total["control"] - total["repeat"]) / MINUTE
    return dict(
        total=total,
        delta=saved,
        repeat=repeat,
        controls=controls,
        verdict=verdict(saved, repeat, controls),
    )


def summarize(docs):
    verify.coverage(docs)
    early, late, meta = later.observations()
    rows = []
    for doc, target in zip(docs, archive.catalog(), strict=True):
        name = doc["name"]
        star = classification(doc, target, early[name], late[name], meta[name]["status"])
        saved = doc["records"]
        star.update(
            methods=timings(doc),
            shard=doc["shard"],
            no_fit=sum(len(v["no_fit"]) for v in saved.values()),
            delegated=sum(bool(v["no_fit"]) for v in saved.values()),
            maxima=sum(len(v["fit"]["ties"]) for v in saved.values()),
        )
        rows.append(star)
    return dict(
        rows=rows,
        science=science(rows),
        budget={k: budget(rows, k) for k in CLOCKS},
        rss={a: max(r["methods"][a]["kib"] for r in rows) for a in study.ALL},
        audit={k: sum(r[k] for r in rows) for k in ("no_fit", "delegated", "maxima")},
    )


def csv_text(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=tuple(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def visits(rows):
    out = []
    for row in rows:
        for ix, arm in enumerate(study.PLAN[row["index"]]):
            v = row["methods"][arm]
            out.append(
                dict(
                    index=row["index"],
                    name=row["name"],
                    partition=row["shard"],
                    position=ix,
                    arm=arm,
                    validation_only=arm == "extra",
                    pid=v["pid"],
                    calls=v["calls"],
                    peak_kib=v["kib"],
                    **{f"{c}_{k}_ns": t for c in CLOCKS for k, t in v[c].items()},
                )
            )
    return csv_text(out)


def predictions(rows):
    out = []
    for r in rows:
        for q, f in r["fits"].items():
            peak = f["peak"]
            first = f["first"]
            test = f["phase"]
            n, d = test.get("fraction", ("", ""))
            out.append(
                dict(
                    index=r["index"],
                    name=r["name"],
                    table=r["table"],
                    reference=r["reference"],
                    primary=r["subset"],
                    truth_days=r["truth"],
                    epochs=r["n"],
                    origin_hjd=r["origin"],
                    density=q,
                    trials=f["trials"],
                    band=first["band"],
                    index_in_band=first["frequency_index"],
                    days=peak["days"],
                    center=peak["center"],
                    duration=peak["duration"],
                    power=peak["power"],
                    depth_mag=peak["depth"],
                    inside=peak["in_transit"],
                    mask=first["mask"],
                    changed_mask=f["changed_mask"],
                    changed_period=f["changed_period"],
                    step_original=first["df"],
                    steps=first["steps"],
                    own_steps=q * first["steps"],
                    match=f["match"],
                    strict=f["strict"],
                    ties=f["ties"],
                    tie_masks=f["masks"],
                    nearest_steps=f["closest"]["steps"],
                    any_match=f["any_match"],
                    any_strict=f["any_strict"],
                    initial=r["initial"],
                    post=f["post"],
                    selected=f["passed"],
                    later=test["n"],
                    inside_later=test["inside"],
                    rank_sum=test["centered"],
                    area=n,
                    circumference=d,
                    tail=test["tail"],
                    supported=test["supported"],
                    reason=test["reason"],
                    **phase_coverage.columns(f["limit"]),
                )
            )
    return csv_text(out)
