"""Show the extra unaltered hosts and the response to one-band controls."""

import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_alerts import analysis, search
from docs.benchmarks.infrared_cadence.windows import FIRST, LAST


def light_curve(r, pos, *, selected):
    v = r.sample
    left, right = v.offsets[pos : pos + 2]
    bases = r.states[pos]
    times = v.times[left:right].tolist()
    require(0 <= selected < len(times), "highlighted visit")
    return dict(
        selected=selected,
        t=times,
        counts=v.counts[left:right].tolist(),
        y=v.flux[:, left:right].tolist(),
        e=v.errors[:, left:right].tolist(),
        mean=[float(q.mean) for q in bases],
        bright=[q.high.tolist() for q in bases],
    )


def document(observed, rows, summary, r):
    hosts = []
    pairs = len(observed) // 2
    field = [d for d in observed if d["sample"] == "field"]
    names = [d for d in observed if d["sample"] == "host"]
    require(pairs == len(names) == len(field) == summary["pairs"], "all paired observations")
    for i, d in enumerate(names):
        require(d["source"] == r.sample.parents[i], "host order")
        if d["review"]:
            light = light_curve(r, i, selected=d["review_visit"])
            require(light["t"][light["selected"]] == d["alert_mjd"], "highlighted date")
            hosts.append(dict(**d, **light))
    require(len(hosts) == summary["host"]["new"], "all new hosts")
    controls = []
    for k in range(len(search.LEVELS) - 2, len(search.LEVELS)):
        for j, (source, visit) in enumerate(zip(r.calendar.source, r.calendar.visit, strict=True)):
            if r.kinds[j, k] != search.NEW:
                continue
            d = field[source]
            pos = 2 * pairs + j * len(search.LEVELS) + k
            require(r.alerts[pos].visit == visit, "one-band alert")
            idx = int(visit)
            original = light_curve(r, pairs + source, selected=idx)
            after = light_curve(r, pos, selected=idx)
            require(original["t"] == after["t"], "control times")
            controls.append(
                dict(
                    name=d["name"],
                    source=d["source"],
                    level=k,
                    original=original,
                    after=after,
                    days=[
                        day
                        for day, w in zip(search.DAYS, r.calendar.lengths[j], strict=True)
                        if w > 0
                    ],
                )
            )
    settings = []
    for j, days in enumerate(search.DAYS):
        level = []
        for k, name in enumerate(search.LEVELS):
            row = rows[j * len(search.LEVELS) + k]
            require((row["days"], row["setting"]) == (days, name), "grid order")
            # Tick counts exceed JS's safe-integer range. Only render Python-computed fractions.
            level.append({key: value for key, value in row.items() if not key.endswith("_ticks")})
        settings.append(level)
    return dict(
        hosts=hosts,
        controls=controls,
        grid=settings,
        levels=analysis.LABELS,
        days=search.DAYS,
        primary=search.PRIMARY,
        limits=[FIRST, LAST],
        interval=summary["added_interval"],
        host=summary["host"],
        field=summary["field"],
    )


def html(doc):
    template = (search.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "data slot")
    raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return template.replace("__DATA__", raw.replace("<", r"\u003c"))
