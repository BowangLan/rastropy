"""Package exact visit dates and the selected interval at each tested brightness."""

import csv
import json
from collections import Counter

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_cadence import analysis, balance
from docs.benchmarks.infrared_cadence import search as s
from docs.benchmarks.infrared_cadence import windows as w

PAIRS = s.HERE.parent / "infrared_controls/pairs.csv"


def packed(v, result, summary):
    with PAIRS.open() as f:
        pairs = list(csv.DictReader(f))
    require([int(r["control"]) for r in pairs] == v.parents.tolist(), "field order")
    rows = []
    groups, _, _ = analysis.strata(v)
    for i, pair in enumerate(pairs):
        left, right = v.offsets[i : i + 2]
        n = int(right - left)
        require(n < 32, "run encoding")
        rows.append(
            dict(
                name=pair["name"],
                id=int(v.parents[i]),
                t=v.times[left:right].tolist(),
                # Retain the original binary64 visit dates for the illustrative slider.
                groups=[j for j, mask in enumerate(groups.values()) if mask[i]],
                patterns={},
            )
        )
    seen = Counter()
    for idx, (i, a, b) in enumerate(result.calendar.patterns.tolist()):
        doc = rows[i]
        key = a * 32 + b
        require(key not in doc["patterns"], "unique slice code")
        runs = []
        for start, stop in result.runs[idx].tolist():
            if start == stop == -1:
                runs.append(0)
            else:
                require(0 <= start and start + 2 <= stop <= len(doc["t"]), "run code")
                runs.append(start * 32 + stop)
        doc["patterns"][key] = runs
        seen[i] += 1
    require(sum(seen.values()) == summary["patterns"], "all eligible slices")
    # A worked example deliberately chosen to show both results at the primary setting.
    selected = next(
        i
        for i, row in enumerate(rows)
        if len(row["t"]) >= 16
        and 0
        < result.outcomes[i, s.DURATION, s.PRIMARY, 2]
        < result.calendar.coverage[i, s.DURATION, 3]
    )
    return dict(sources=rows, default=selected)


def content(data, summary):
    return dict(
        **packed(data["field"], data["result"], summary),
        limits=[w.FIRST, w.LAST],
        days=w.DAYS,
        levels=analysis.LABELS,
        primary=s.PRIMARY,
        duration=s.DURATION,
        summary=summary,
        balance=balance.display(data["field"], data["result"]),
        costs=data.get("costs"),
        clocks=data.get("visits", []),
    )


def html(doc):
    template = (s.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return template.replace("__DATA__", raw.replace("<", r"\u003c"))
