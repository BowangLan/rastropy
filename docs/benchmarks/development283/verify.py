"""Offline archive audit. These jobs were on different machines."""

import json
import math
import re
from copy import deepcopy

from analysis import HERE, KINDS, analyze, audit, counts, load, prior
from check_parity import NATIVE, check
from report import canonical, digest, read, require, sha
from verify_archive import decisions

GRID_REV = "f98796e50211d567e3ab8478598fbbc24af523b4"
FIELD_REV = "0d744027ad259754af6e5754aba3495a7a150755"
JOBS = {
    "kepler": "f86b3b9ecbd419aa5bfd4f54b8e48c205acb0c5f37be931419e58e769fd822e9",
    "ztf": "e50301cc8c9744799f0229fea0c7db26f9c009853f71d507d64990ff78948785",
    "holdout": "68070471b42be277820b8605d33499101ba33270ec9664d6505e341f3f532aea",
}


def reject(records, path, value):
    altered = deepcopy(records)
    dest = altered
    for key in path[:-1]:
        dest = dest[key]
    require(dest[path[-1]] != value, "ineffective mutation")
    dest[path[-1]] = value
    try:
        audit(altered)
    except ValueError:
        return
    raise AssertionError(f"accepted mutation {path}")


def mutations(records):
    survey = ("ztf", "series", "super", 20)
    candidate = ("holdout", "series", "medium", 5)
    trial = ("kepler", "rounds", 3, "samples", "current")
    for path, value in [
        (("kepler", "complete"), False),
        (("kepler", "host", "cpus"), [1, 2]),
        (("kepler", "rounds", 6, "order"), []),
        (("kepler", "rounds", 1, "checks", "control-current", "inline_pngs_reference"), 8),
        ((*trial, "observation"), "0" * 64),
        ((*trial, "elapsed_ns"), 1),
        ((*trial, "transit", "restored"), False),
        ((*trial, "workers"), 3),
        ((*survey, "index"), 4),
        ((*survey, "output", "sha256"), "f" * 64),
        ((*survey, "rss_kib"), 0),
        (("ztf", "plan", "stars", 4, 1), 1),
        (("holdout", "seed"), 0),
        (("holdout", "extra"), {}),
        (("holdout", "counts", "super", "reference_windows"), 1),
        ((*candidate, "warnings"), [["UserWarning", "changed"]]),
        ((*candidate, "cpu_ns"), -1),
        ((*candidate, "calls"), 2),
        ((*candidate, "native"), "a" * 64),
        ((*candidate, "input"), "b" * 64),
        ((*candidate, "output", "peaks", 1, 1), -1),
        ((*candidate, "arm"), "other"),
    ]:
        reject(records, path, value)


def peak_check(holdout):
    archive = read(HERE / "selection.json")
    require(
        digest(archive) == "60d163f9a0cfd2bed3b0c2794d9e06c18be645a9d034b44ca28307dad45d0e3f",
        "stock factorial run",
    )
    stock = archive["selection"]
    require(sha(HERE / "selection.py") == stock["driver"], "stock driver")
    require(stock["example"] == sha(HERE.parents[2] / "examples/short_transits.py"), "example")
    replay = read(HERE / "peak-replay.json")
    require(
        replay["native"] == NATIVE and replay["driver"] == sha(HERE / "replay_peaks.py"),
        "peak replay identity",
    )
    baseline = holdout["series"]["super"][0]
    rows = stock["rows"]
    require(all(r["input"] == baseline["input"] for r in rows.values()), "curves")
    require(baseline["output"].items() <= rows["default"].items(), "held-out output")
    require(rows["default"]["sha256"] == rows["both"]["sha256"], "frozen inputs")
    require(rows["photometry"]["peaks"] == rows["default"]["peaks"], "photometry only")
    require(rows["grid"]["peaks"] == rows["limited"]["peaks"], "grid only")
    for mode in ("limited", "grid", "photometry", "both"):
        require(
            replay["rows"][mode] == dict(accepted=64, restored=True, sha256=rows[mode]["sha256"]),
            "reconstructed stock result",
        )
    indices = [
        i
        for i, (a, b) in enumerate(
            zip(rows["default"]["peaks"], rows["limited"]["peaks"], strict=True)
        )
        if a != b
    ]
    require(indices == [r["index"] for r in stock["switches"]] == [11, 21, 36], "peak changes")
    for row in stock["switches"]:
        require(row["default"]["mask"] == row["limited"]["mask"], "event membership")
        for mode in ("limited", "default"):
            result = row[mode]
            require(
                rows[mode]["peaks"][row["index"]] == [row["source"], result["trial"], 2],
                "selected trial",
            )
            gap = (result["power"] - result["other"]) / math.ulp(result["power"])
            require(0 <= gap == result["gap_ulps"] <= 4, "peak separation")
            if gap == 0:
                require(result["ties"] >= 2, "tied maximum")


def verify():
    records = load()
    require(set(records) == set(KINDS), "missing experiment")
    for name, item in records.items():
        require(digest({name: item}) == JOBS[name], "GitHub record digest")
        rev = FIELD_REV if name == "holdout" else GRID_REV
        require(item["host"]["revision"] == rev, "measured source")
    for key in ("sources", "native", "wheels", "kernels"):
        require(len({digest(data[key]) for data in records.values()}) == 1, "build identity")
    rows = analyze(records)
    earlier = read(prior.HERE / "measurements.json")["kepler"]
    require(
        earlier["rounds"][0]["samples"]["stock"]["observation"]
        == records["kepler"]["rounds"][0]["samples"]["stock"]["observation"],
        "changed notebook",
    )
    sizes = [w["reference_windows"] for _, w in counts(records)]
    require(
        sizes == [161684475, 1293475800, 5173903200, 780391520, 3121566080, 12486264320],
        "window counts",
    )
    require(len(rows) == 8 and all(r["stable"] for r in rows), "controls")
    require(
        [r["pairs"][0]["decision"] for r in rows] == ["Gain"] * 5 + ["At least 100×"] * 3,
        "performance classifications",
    )
    page = (HERE / "results.html").read_text()
    (embedded,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', page)
    require(canonical(json.loads(embedded)) == canonical(rows), "chart mismatch")
    mutations(records)
    decisions()
    check()
    peak_check(records["holdout"])
    print("Verified three jobs, eight endpoints, two stock populations and 22 negative cases")


if __name__ == "__main__":
    verify()
