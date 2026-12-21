"""Source-paired recovery estimates and the tables used in the observing guide."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.wise_history import analysis as a

KEYS = ("alerts", "sources", "repeats", "first", "any", "earlier")
PRIMARY = dict(days=90, level="flux50")


def tabulate(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def census(seen, weights, lo, n):
    group = slice(lo, lo + n)
    out = {}
    for k in KEYS:
        counts = seen[k][group].astype(np.int64)
        plain, blocks = counts.T
        out[k] = dict(
            plain=int(plain.sum()),
            blocks=int(blocks.sum()),
            change=a.interval(blocks - plain, 1, weights, scale=n),
        )
        if k in ("sources", "first", "any"):
            status = a.categories(plain, blocks)
            out[k]["transitions"] = dict(
                zip(a.CATEGORIES, np.bincount(status, minlength=4).tolist(), strict=True)
            )
    out["decisions"] = dict(
        zip(a.CATEGORIES, seen["decisions"][group].sum(axis=0).tolist(), strict=True)
    )
    for k in a.RULES:
        require(out["alerts"][k] == out["repeats"][k] + out["sources"][k], "repeated reviews")
        require(out["any"][k] == out["first"][k] + out["earlier"][k], "earlier matches")
    return out


def observations(rows, seen):
    for i, r in enumerate(rows):
        t = {k: r[k] for k in ("sample", "parent", "source", "name", "visits", "ref_mjd")}
        t.update(eligible=max(0, int(r["visits"]) - 2))
        for j, policy in enumerate(a.RULES):
            start = seen["time"][i, j]
            t[policy + "_mjd"] = "" if np.isnan(start) else float(start)
            for key in KEYS:
                t[policy + "_" + key] = int(seen[key][i, j])
        t.update(zip(a.CATEGORIES, map(int, seen["decisions"][i]), strict=True))
        yield t


def settings(rows):
    for row in rows:
        line = {k: row[k] for k in ("days", "level", "ticks")}
        for key, value in row["total"].items():
            line[key + "_ticks"] = value
        for denom in ("all", "observed"):
            for key, est in row[denom].items():
                for suffix, value in zip(("", "_low", "_high"), est, strict=True):
                    line[f"{denom}_{key}" + suffix] = value
        line["sources_lost"], line["sources_gained"] = row["different"]
        yield line


def visits(v, rows, answer):
    """Join the physical visit, the original flags and all possible first-visit injections."""
    fields = search.fields(v)
    start = int(v.offsets[a.N])
    for i, (a0, b) in enumerate(zip(fields.offsets[:-1], fields.offsets[1:], strict=True)):
        ticks = search.windows.ticks(fields.times[a0:b])
        times = [a.lengths(ticks, d)[1] for d in search.DAYS]
        for j in range(a0, b):
            k = j - a0
            line = dict(
                source=int(fields.parents[i]),
                name=rows[i + a.N]["name"],
                visit=k,
                mjd=float(fields.times[j]),
                eligible=int(k >= 2),
            )
            for d, day in enumerate(search.DAYS):
                line[f"ticks_{day}"] = times[d][k]
            for p, method in enumerate(a.RULES):
                line[method] = int(answer.flags[start + j, p])
                for klevel, level in enumerate(search.LEVELS):
                    line[method + "_" + level] = int(answer.new[j, klevel, p])
            yield line


def science(v, answers):
    result = a.evaluate(v, *answers)
    meta = a.dates(v)
    states = a.observed(v, result.flags, [float(r["ref_mjd"]) for r in meta])
    weights = a.replicates()
    population = {k: census(states, weights, lo, a.N) for k, lo in (("host", 0), ("field", a.N))}
    sources = list(observations(meta, states))
    recovery = list(a.pulses(result, weights))
    require(len(recovery) == 49 and len(sources) == 1164, "complete study")
    (main,) = [
        p for p in recovery if (p["days"], p["level"]) == (PRIMARY["days"], PRIMARY["level"])
    ]
    whole = list(visits(v, meta, result))
    require(len(whole) == 3996 and sum(x["eligible"] for x in whole) == 3406, "field visits")
    # Verify the table against sums of per-visit weights, including loss of
    # credit where unmodified data already triggered a joint alert.
    for row in recovery:
        for policy in a.RULES:
            key = policy + "_" + row["level"]
            duration = f"ticks_{row['days']}"
            require(
                all(not (x[policy] or not x["eligible"]) for x in whole if x[key]),
                "new first-visit alerts only",
            )
            require(
                row["total"][policy] == sum(x[duration] for x in whole if x[key]),
                "weighted recovery",
            )
    return dict(observed=population, recovery=recovery, primary=main), dict(
        sources=sources, visits=whole, settings=list(settings(recovery))
    )
