"""Check every comparison stage, source order, review and visit mapping."""

import json
import lzma
import math

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.doctor_check import catalog
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.wise_split import inputs, measure

ARCHIVE = inputs.HERE / "evidence"
INDEX = "50e31809c50c26b918a4e4cebdfd091ab47f048b9bd0554a224fef32c40d7b07"
SOURCES = ("inputs.py", "measure.py", "METHOD.md", "power.json")


def stages():
    return ["full", "restricted", *(key + "-" + part for key in inputs.SPLITS for part in "AB")]


def compare(stock, rust):
    """Allow only build, dispatch and independent scalar cross-check fields to differ."""
    expected = dict(
        python="3.12.16",
        system="Linux",
        machine="x86_64",
        numpy="2.5.5",
        astropy="7.2.4",
        power=inputs.POWER,
        method=inputs.METHOD,
    )
    require(stock["info"] == rust["info"] == expected, "same runtime and data")
    require(stock["scalar"] is True and rust["scalar"] is False, "verification roles")
    build = catalog.read(7)["x86312"][0]["native"]
    require(stock["binary"] is None and rust["binary"] == build, "wheel identity")
    require(
        stock["sha256"] == rust["sha256"] and stock["compressed"] == rust["compressed"],
        "identical results",
    )
    n = edges = 0
    unique = set()
    for key, a, b in zip(stages(), stock["stages"], rust["stages"], strict=True):
        require(a["name"] == key and b == dict(a, error=None), "matching stage")
        require(
            a["error"] is None
            if key in ("full", "restricted")
            else (len(a["error"]) == 2 and all(0 <= x <= 1e-12 for x in a["error"])),
            "photometry bound",
        )
        require(a["sha256"] not in unique, "distinct stages")
        unique.add(a["sha256"])
        require(a["fits"] == (1686 if key == "full" else 1510), "all eligible fits")
        n += a["fits"]
        edges += a["edges"]
    require(
        stock["dispatch"] == []
        and rust["dispatch"] == [[["stats.bayesian_blocks", "rust", "measures"], n]],
        "native count",
    )
    return n, edges


def inspect_row(curve, i, row):
    """Check consistency of the full review decision with the archived bright visits."""
    v, labels = curve
    lo, hi = map(int, v.offsets[i : i + 2])
    ids = labels[lo:hi].tolist()
    times = v.times[lo:hi].tolist()
    parent, n, passed, peak, single, masks = row
    require(parent == v.parents[i] and n == hi - lo and type(passed) is bool, "source identity")
    if n < 2:
        require(not passed and masks is None and peak is None and single is None, "short curve")
        return None
    require(len(masks) == 2, "two masks")
    for m in masks:
        require(m == sorted(set(m)) and set(m) < set(ids), "mask support")
    joint = set(masks[0]) & set(masks[1])
    # Adjacency is measured in the fitted sequence, including when old positions were skipped.
    run = any(a in joint and b in joint for a, b in zip(ids, ids[1:]))
    require((peak is not None) == run, "priority run")
    require((single is not None) == (bool(joint) and not run), "review availability")
    if run:
        first, last, w1, w2, score = peak
        left, right = times.index(first), times.index(last)
        require(
            left < right
            and all(t in joint for t in ids[left : right + 1])
            and (not left or ids[left - 1] not in joint)
            and (right == n - 1 or ids[right + 1] not in joint)
            and all(x in times[left : right + 1] for x in (w1, w2))
            and math.isfinite(score),
            "selected run",
        )
    if single is not None:
        k, t, score = single
        require(k in joint and times[ids.index(k)] == t and math.isfinite(score), "review position")
        return [ids.index(k), t, score]
    return None


def check_group(curve, indices, value):
    require(check.arrays(*curve.data, curve.ids) == value["samples"], "group inputs")
    if indices is not None:
        require(check.arrays(indices) == value["members"], "assigned exposure rows")
    else:
        require(value["members"] is None, "unsplit input")
    records = value["records"]
    require(len(records) == len(curve.data.parents), "one report per source")
    original = value["results"]
    require(check.arrays(*curve.data) == original["samples"], "solver inputs")
    require(
        digest(canonical([x[:4] for x in records])) == original["predictions"], "candidate list"
    )
    alerts = [inspect_row(curve, i, x) for i, x in enumerate(records)]
    require(digest(canonical(alerts)) == value["review"], "review scores")


def read(*, scalar=False):
    raw = (ARCHIVE / "index.json").read_bytes()
    require(digest(raw) == INDEX, "publication")
    index = json.loads(raw)
    require(
        {name: sha(inputs.HERE / name) for name in SOURCES} == index["sources"], "analysis revision"
    )
    reports = []
    for mode in ("stock", "rust"):
        raw = (ARCHIVE / (mode + ".json")).read_bytes()
        require(digest(raw) == index[mode], "worker metadata")
        reports.append(json.loads(raw))
    n, edges = compare(*reports)
    blob = (ARCHIVE / "groups.jsonl.xz").read_bytes()
    require(digest(blob) == reports[0]["compressed"], "stored groups")
    payload = lzma.decompress(blob)
    require(digest(payload) == reports[0]["sha256"], "group digest")
    sample, rows = inputs.load(scalar=scalar)
    groups = {}
    for line, stage, actual in zip(
        payload.splitlines(keepends=True),
        reports[0]["stages"],
        measure.series(sample, rows),
        strict=True,
    ):
        key, curve, ids, error = actual
        value = json.loads(line)
        require(
            canonical(value) + b"\n" == line and digest(line) == stage["sha256"], "verified stage"
        )
        require(key == stage["name"] == value["name"], "split schedule")
        require(
            stage["fits"] == value["results"]["fits"]
            and stage["edges"] == value["results"]["counts"][0],
            "operation count",
        )
        if scalar and ids is not None:
            require(error is not None and max(error) <= 1e-12, "independent check")
        check_group(curve, ids, value)
        groups[key] = value["records"]
    return sample, groups, dict(fits=n, edges=edges, stages=len(groups))
