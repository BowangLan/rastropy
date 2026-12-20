"""Check live dependencies, recorded observations, trial counts and reporting decisions."""

import json
import re
from copy import deepcopy

from report import (
    HERE,
    PRIOR,
    VERSIONS,
    analyze,
    audit,
    canonical,
    classify,
    digest,
    hex_digest,
    read,
    require,
    sha,
    summarize,
)
from run import ARMS

JOB_SHA = "524d9fd2a1691de39bb3cd3c620c9e0931e52bb382196cf739f673b4693f8ac6"
REVISION = "aefabb7a1f656be3b12027e471742fc34323db0c"
REAL = {
    "kepler": "22284b342467ecd830b9013ed70ad0ce2ae301dc0e50b048ce68bd13aedef1cd",
    "ztf": "95ca12fe7e5b0a3f8463ba14604c9eb28029ccbb3a5939691528b6c385397ad0",
}


def real():
    cases = 0
    values = 0
    for name, checksum in REAL.items():
        path = HERE / f"{name}-real.json"
        require(sha(path) == checksum, "changed differential evidence")
        data = read(path)
        require(data["driver"] == sha(HERE / "real.py"), "changed differential driver")
        require(data["versions"] == VERSIONS, "different reference")
        require(hex_digest(data["kernel"]) and hex_digest(data["native"]), "binary identities")
        if name == "kepler":
            inputs = [("short", 64706), ("long", 63797)]
            grid = [10000, 6]
            used = [1, 3]
        else:
            inputs = read(PRIOR)["survey"]["plan"]["stars"]
            grid = [2048, 5]
            used = [1, 1]
        for row, (key, n) in zip(data["rows"], inputs, strict=True):
            require(row["label"] == key and row["sizes"] == [n] * 3 + grid, "real data")
            require(row["oversample"] == 10, "sampling")
            require(len(row["inputs"]) == 5 and all(map(hex_digest, row["inputs"])), "inputs")
            require(set(row["results"]) == {"likelihood", "snr"}, "objectives")
            for r in row["results"].values():
                require(r["used"] == used and not r["warnings"], "worker count or warnings")
                require(len(r["outputs"]) == 7 and all(map(hex_digest, r["outputs"])), "fields")
                cases += len(used)
                values += len(used) * grid[0] * 7
    require((cases, values) == (136, 2395008), "differential coverage")
    print(cases, "real kernel comparisons covering", values, "returned values")


def rejects(data, path, value):
    altered = deepcopy(data)
    node = altered
    for key in path[:-1]:
        node = node[key]
    require(node[path[-1]] != value, f"ineffective mutation {path}")
    node[path[-1]] = value
    try:
        audit(altered)
    except ValueError:
        return
    raise AssertionError(f"accepted mutation {path}")


def mutations(data):
    z = ("ztf", "series", "super", 20)
    k = ("kepler", "rounds", 6)
    sample = (*k, "samples", "current")
    for path, value in [
        (("ztf", "complete"), False),
        (("ztf", "sources", "uv.lock"), "0" * 64),
        (("ztf", "plan", "source"), "a" * 40),
        (("ztf", "plan", "stars", 30, 1), 0),
        (("ztf", "series", "large"), []),
        ((*z, "index"), 100),
        ((*z, "calls"), 3),
        ((*z, "rss_kib"), 0),
        ((*z, "output", "sha256"), "0" * 64),
        ((*z, "input"), "f" * 64),
        ((*z, "warnings"), [["UserWarning", "changed"]]),
        (("kepler", "host", "cpus"), [0, 1]),
        (("kepler", "wheels", "current"), "e" * 64),
        (("kepler", "kernels", "current"), "d" * 64),
        (("kepler", "rounds", 0, "samples", "control", "observation"), "c" * 64),
        ((*k, "order"), []),
        ((*k, "checks", "control-previous", "inline_pngs_reference"), 8),
        ((*k, "checks", "stock-current", "selected_observations_match"), False),
        ((*sample, "cell_wall_ns", "cell-15"), 0),
        ((*sample, "search_cell_ns"), 1),
        ((*sample, "workers"), 2),
        ((*sample, "transit", "restored"), False),
        (
            (*sample, "terminal_sha256"),
            data["kepler"]["rounds"][0]["samples"]["stock"]["terminal_sha256"],
        ),
    ]:
        rejects(data, path, value)


def decisions():
    for low, mid, high, result in [
        (100, 101, 110, "At least 100×"),
        (99.99, 101, 110, "Gain"),
        (1, 1.06, 1.1, "Inconclusive"),
        (1.01, 1.05, 1.1, "Inconclusive"),
        (0.8, 0.9, 0.99, "Regression"),
        (0.8, 0.9, 1, "Inconclusive"),
    ]:
        pair = dict(low=low, ratio=mid, high=high)
        require(classify(pair, True) == result, "decision boundary")
        require(classify(pair, False) == "Inconclusive", "control veto")
    for n, stable in [(949, False), (950, True), (1050, True), (1051, False)]:
        times = {arm: [1000] * 8 for arm in ARMS}
        times["stock"] = [n] * 8
        require(summarize("super", times)["stable"] is stable, "control boundary")


def main():
    data = read(HERE / "measurements.json")
    require(set(data) == {"kepler", "ztf"} and digest(data) == JOB_SHA, "GitHub job digest")
    require(data["ztf"]["host"]["revision"] == REVISION, "wrong measured revision")
    rows, history = analyze(data)
    require(len(rows) == 5, "missing endpoint")
    require(
        history == dict(kepler=False, medium=True, large=True, super=True),
        "cross-host comparison",
    )
    paths = read(HERE / "paths.json")
    earlier = read(PRIOR)["notebook"]["rounds"][0]["samples"]["reference"]
    require(
        paths["original"] == earlier["observation"]
        and paths["translated"] == data["kepler"]["rounds"][0]["samples"]["stock"]["observation"]
        and paths["target"] == "/home/runner/work/rastropy/rastropy"
        and paths["products"] == 17
        and list(paths["occurrences"].values()) == [0] + [17] * 2 + [18] * 5 + [19] * 9,
        "Lightkurve metadata comparison",
    )
    page = (HERE / "results.html").read_text()
    (embedded,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', page)
    require(canonical(json.loads(embedded)) == canonical(rows), "chart series")
    mutations(data)
    decisions()
    real()
    print("Checked the four-arm benchmark, negative cases and reporting thresholds")


if __name__ == "__main__":
    main()
