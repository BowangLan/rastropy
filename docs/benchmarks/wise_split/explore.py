"""Prepare a standalone view of the original exposures and all 34 split outcomes."""

import json

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.wise_split import graphic, inputs


def contents(sample, records, hosts, outcomes):
    full = sample.full.data
    v = sample.restricted.data
    bounds = np.r_[0, np.cumsum(v.counts)]
    curves = []
    offsets = []
    for q in graphic.arranged(hosts):
        i = int(np.searchsorted(full.parents, q["parent"]))
        first, last = v.offsets[i : i + 2]
        pos = first + sample.restricted.ids[first:last].tolist().index(q["visit"])
        a, b = map(int, bounds[pos : pos + 2])
        require(q["date"] == v.times[pos] and b - a == q["exposures"], "target alignment")
        curves.append(
            dict(
                id=q["parent"],
                name=q["name"],
                short=graphic.short(q["name"]),
                date=q["date"],
                near=q["near"],
                t=sample.dates[a:b].tolist(),
                y=sample.flux[:, a:b].tolist(),
                e=sample.errors[:, a:b].tolist(),
                retained=q["restricted"],
                target=q["visit"],
                count=q["random"],
                high=q["random_high"],
                outcomes=[],
            )
        )
        offsets.append((a, b, i))
    for split in inputs.SPLITS:
        left, right = inputs.partition(v.counts, split)
        inputs.validate(v.counts, left, right)
        for row, (a, b, i) in zip(curves, offsets, strict=True):
            start, end = np.searchsorted(left, [a, b])
            members = (left[start:end] - a).tolist()
            item = next(x for x in outcomes if x["parent"] == row["id"] and x["split"] == split)
            sides = []
            for name, which in (("A", "left"), ("B", "right")):
                res = records[split + "-" + name][i]
                phases = [row["target"] in mask for mask in res[5]]
                require(all(phases) == bool(item[which + "_high"]), "high flags")
                selected = res[4][0] if res[4] else None
                sides.append(dict(category=item[which], high=phases, index=selected))
            row["outcomes"].append(
                dict(A=members, sides=sides, same=bool(item["both"]), high=bool(item["both_high"]))
            )
    return dict(hosts=curves, splits=inputs.SPLITS)


def html(doc):
    source = (inputs.HERE / "explorer.html").read_text()
    require(source.count("__DATA__") == 1, "plot data")
    raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return source.replace("__DATA__", raw.replace("<", r"\u003c"))
