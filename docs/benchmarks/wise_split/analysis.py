"""Compare review locations by the positions of their original visits."""

import csv
from statistics import median

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.wise_split import inputs

OBSERVED = "0497d4e70796d3a3589ee200588c3ad6f259ed08f30140b019863d95f043aa82"
MISSING = "Missing visit"
SHORT = "Too short"
SAME = "Same visit"
OTHER = "Other visit"
RUN = "Run"
ABSENT = "No alert"


def originals(full):
    path = inputs.HERE.parent / "infrared_alerts/observed.csv"
    require(sha(path) == OBSERVED, "external reference")
    with path.open() as f:
        pairs = list(csv.DictReader(f))
    comparison = pairs[::2] + pairs[1::2]
    labels = []
    changed = 0
    for i, (row, prior) in enumerate(zip(full, comparison, strict=True)):
        parent, n, _, peak, single, _ = row
        require(
            parent == int(prior["source"])
            and n == int(prior["visits"])
            and int(prior["run"]) == int(peak is not None)
            and int(prior["review"]) == int(single is not None),
            "unmodified selection",
        )
        if single is not None or peak is not None:
            date = single[1] if single else (peak[2] + peak[3]) / 2
            require(date == float(prior["alert_mjd"]), "original date")
            score = single[2] if single else peak[4]
            changed += int(score != float(prior["score"]))
        if single is not None:
            require(
                single[0] == int(prior["review_visit"]) and prior["sample"] == "host", "review ID"
            )
            labels.append(dict(i=i, name=prior["name"], near=int(prior["within_90_days"])))
    require(len(labels) == 16 and sum(q["near"] for q in labels) == 15, "original reviews")
    return labels, changed


def review(row):
    return None if row[4] is None else row[4][0]


def outcome(row, target, retained):
    if target not in retained:
        return MISSING, False
    if row[1] < 2:
        return SHORT, False
    high = all(target in b for b in row[5])
    if row[3] is not None:
        return RUN, high
    if review(row) == target:
        require(high, "review without coincident excess")
        return SAME, True
    if row[4] is not None:
        return OTHER, high
    require(not high, "missed joint visit")
    return ABSENT, False


def location(sample, target, records):
    i = target["i"]
    parent, n, _, _, extra, _ = records["full"][i]
    pos = extra[0]
    labels = sample.restricted.ids
    a, b = sample.restricted.data.offsets[i : i + 2]
    kept = labels[a:b].tolist()
    count = sample.full.data.counts[sample.full.data.offsets[i] + pos]
    expected = outcome(records["restricted"][i], pos, kept)[0]
    available = pos in kept and len(kept) >= 2
    key = dict(
        parent=parent,
        name=target["name"],
        near=target["near"],
        visit=pos,
        date=extra[1],
        exposures=int(count),
        visits=n,
        retained=len(kept),
        available=int(available),
        restricted=expected,
    )
    rows = []
    for s in inputs.SPLITS:
        a, b = [outcome(records[s + "-" + x][i], pos, kept) for x in "AB"]
        rows.append(
            dict(
                split=s,
                parent=parent,
                left=a[0],
                right=b[0],
                left_high=int(a[1]),
                right_high=int(b[1]),
                both_high=int(a[1] and b[1]),
                both=int(a[0] == b[0] == SAME),
            )
        )
    for prefix, r in zip(("alternate", "early"), rows[:2], strict=True):
        key.update({prefix + "_" + k: v for k, v in r.items() if k not in ("split", "parent")})
    key.update(
        random=sum(d["both"] for d in rows[2:]), random_high=sum(d["both_high"] for d in rows[2:])
    )
    return key, rows


def cohort(records, group, indices, key):
    n = len(indices)
    full = [review(records["full"][i]) for i in indices]
    prev = [review(records["restricted"][i]) for i in indices]
    a = [records[key + "-A"][i] for i in indices]
    b = [records[key + "-B"][i] for i in indices]
    require(all(x[:2] == y[:2] for x, y in zip(a, b, strict=True)), "shared eligibility")
    left = {i: review(row) for i, row in enumerate(a) if row[4] is not None}
    right = {i: review(row) for i, row in enumerate(b) if row[4] is not None}
    shared = left.keys() & right.keys()
    matched = {i for i in shared if left[i] == right[i]}
    older = [records["full"][i] for i in indices]
    return dict(
        split=key,
        sample=group,
        n=n,
        fitted=sum(q[1] >= 2 for q in a),
        full=sum(v is not None for v in full),
        restricted=sum(v is not None for v in prev),
        retained_at_original=sum(v is not None and v == q for v, q in zip(prev, full, strict=True)),
        A=len(left),
        B=len(right),
        either=len(left.keys() | right.keys()),
        both=len(shared),
        same=len(matched),
        new=sum(left[i] != full[i] for i in matched),
        new_vs_restricted=sum(left[i] != prev[i] for i in matched),
        replaces_run=sum(older[i][3] is not None for i in matched),
    )


def aggregate(keys, rows, cohorts):
    out = []
    for k in inputs.SPLITS:
        results = [r for r in rows if r["split"] == k]
        cases = [q for q in cohorts if q["split"] == k]
        require(len(results) == len(keys) and len(cases) == 2, "split coverage")
        require(
            all(r["parent"] == q["parent"] for r, q in zip(results, keys, strict=True)), "ordering"
        )
        hits = sum(r["both"] for r in results)
        near = sum(r["both"] * q["near"] for r, q in zip(results, keys, strict=True))
        high = sum(r["both_high"] for r in results)
        require(near <= hits <= high and cases[0]["same"] - cases[0]["new"] == hits, "paired count")
        out.append(dict(split=k, both=hits, near=near, high=high))
    return out


def extrema(values):
    return dict(min=min(values), median=median(values), max=max(values))


def summarize(sample, records):
    names, delta = originals(records["full"])
    keys, rows = [], []
    for item in names:
        host, locations = location(sample, item, records)
        keys.append(host)
        rows.extend(locations)
    n = len(sample.full.data.parents) // 2
    cohorts = [
        cohort(records, group, idx, k)
        for k in inputs.SPLITS
        for group, idx in (("host", range(n)), ("field", range(n, 2 * n)))
    ]
    results = aggregate(keys, rows, cohorts)
    return (
        keys,
        rows,
        cohorts,
        results,
        dict(
            scores_changed=delta,
            original=len(keys),
            available=sum(q["available"] for q in keys),
            near=sum(q["near"] for q in keys),
            retained=sum(q["restricted"] == SAME for q in keys),
            missing=sum(q["restricted"] == MISSING for q in keys),
            short=sum(q["restricted"] == SHORT for q in keys),
            alternate=results[0],
            early=results[1],
            random={k: extrema([r[k] for r in results[2:]]) for k in ("both", "near", "high")},
            hosts={
                k: extrema([r[k] for r in cohorts[4::2]]) for k in ("either", "both", "same", "new")
            },
            fields={
                k: extrema([r[k] for r in cohorts[5::2]]) for k in ("either", "both", "same", "new")
            },
            visits=len(sample.full.data.times),
            retained_visits=len(sample.restricted.data.times),
            exposures=len(sample.rows),
            n=n,
        ),
    )
