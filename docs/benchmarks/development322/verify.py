"""Recheck matched-host timing, the separate state audit and failure detection."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy

import scaling
from run import GRID, HERE, ROOT, matched, sources

from docs.benchmarks.development275.schedule import ENV, require

REVISION = "26d45d7a84b0172829e0c8efca9e2f5037f728aa"
JOB = "50249241503"
SCALE_REVISION = "1716b5904880e9dd22aab68f92c74443a69f475d"
SCALE_JOB = "50250457968"
SENS = "gammapy.ParameterSensitivityEstimator.ts_asimov|"
SIG = SENS + "rust|normalization"
REF = SENS + "gammapy|reference"
FIT = "gammapy.WStatFitStatistic.stat_sum_dataset|"
MODELS = "gammapy.Datasets.models|"
COV = "gammapy.Covariance."
OTHER = {
    FIT + "rust|profile",
    FIT + "gammapy|reference",
    MODELS + "rust|shared variance",
    MODELS + "gammapy|reference",
    COV + "get_subcovariance|rust|",
    COV + "set_subcovariance|rust|",
}
FILES = {f"spectrum_analysis/pha_obs{n}.fits" for n in [23523, 23526, 23559, 23592]}
FILES.add("spectrum_analysis/spectrum_dataset.yaml")


def read(name):
    return json.loads((HERE / name).read_bytes())


def hashes(values, count):
    require(len(values) == count and all(re.fullmatch("[0-9a-f]{64}", h) for h in values), "hashes")


def positive(values):
    require(all(type(v) is int and v > 0 for v in values), "positive counts")


def validate(doc, index, pinned):
    info = doc["info"]
    require(info["revision"] == REVISION and info["job"] == JOB and info["slot"] == index, "host")
    require(info["sources"] == pinned and len(info["affinity"]) == 1, "identity")
    require(info["python"].startswith("3.12.16") and info["cpu"], "runtime")
    hashes([info["native"], info["wheel"]], 2)
    versions = {k.lower(): v for k, v in info["packages"].items()}
    require("rastropy" not in versions and "ray" not in versions, "isolated import")
    for key, version in (
        ("gammapy", "2.2"),
        ("astropy", "7.2.4"),
        ("numpy", "2.5.5"),
        ("scipy", "1.18.1"),
    ):
        require(versions[key] == version, key)
    rows = doc["results"]
    require(len(rows) == 8, "four arms twice")
    stock = next(r["observed"] for r in rows if r["role"] == "stock")
    require(len(stock["fits"]) == 2 and all(0 < v < 100 for v in stock["fits"]), "fits")
    require(
        stock["snapshots"].keys()
        == json.loads((matched.PRIOR / "checkpoints.json").read_bytes()).keys(),
        "checkpoints",
    )
    hashes(stock["snapshots"].values(), 19)
    hashes(stock["plots"], 8)
    hashes([stock["stdout"], stock["stderr"]], 2)
    require(stock["products"].keys() == FILES, "files")
    hashes(stock["products"].values(), 5)
    require(all(len(w) == 5 for w in stock["warnings"]), "warnings")
    routes = {}
    for i, row in enumerate(rows):
        role = matched.ROLES[matched.ORDERS[index][i % 4]]
        require(row["role"] == role and row["phase"] == ("warm" if i < 4 else "timed"), "schedule")
        active = role in ("current", "previous")
        require(row["native"] == (info["native"] if active else None), "native")
        require(row["observed"] == stock, "same-host observations")
        require(row["raw_files"].keys() == FILES, "original products")
        hashes(row["raw_files"].values(), 5)
        calls = row["calls"]
        require(routes.setdefault(role, calls) == calls, "repeat routes")
        want = OTHER | {SIG, REF} if active else set()
        if role == "current":
            want.add(GRID)
        require(calls.keys() == want, "dispatch")
        positive(calls.values())
        t, scan = row["times"], row["searches"]
        require(len(t) == 109 and len(scan) == 41, "statement and search counts")
        require(all(len(pair) == 2 for pair in t + scan), "clock pairs")
        positive([row["peak_kib"], *(v for pair in t + scan for v in pair)])
        for j in (0, 1):
            require(sum(a[j] for a in scan) <= t[72][j] + t[105][j], "nested clocks")
    prior, cur = routes["previous"], routes["current"]
    require(cur[GRID] > 3000 and cur[REF] == 82, "native coverage")
    require(prior[SIG] == cur[SIG] + cur[GRID], "trial counts")
    require(all(cur[k] == prior[k] for k in OTHER | {REF}), "same other operations")
    return cur


def reject(doc, index, pins):
    i = next(i for i, r in enumerate(doc["results"]) if r["role"] == "current")
    changes = [
        (("phase",), "timed"),
        (("native",), None),
        (("peak_kib",), -1),
        (("times", 108, 0), 0),
        (("times", 0, 1), -3),
        (("searches",), []),
        (("searches", 0, 1), 10**20),
        (("searches", 1, 0), -2),
        (("raw_files",), {}),
        (("observed", "fits", 0), -25),
        (("observed", "plots", 3), "a" * 64),
        (("observed", "snapshots"), {}),
        (("observed", "warnings"), [["x"]]),
        (("observed", "products"), {}),
        (("observed", "stdout"), "0" * 64),
        *((("calls", key), 0) for key in sorted(OTHER | {REF, SIG, GRID})),
    ]
    for keys, new in changes:
        bad = deepcopy(doc)
        node = bad["results"][i]
        for key in keys[:-1]:
            node = node[key]
        node[keys[-1]] = new
        try:
            validate(bad, index, pins)
        except ValueError:
            continue
        raise ValueError(f"undetected change {keys}")
    return len(changes)


def audit():
    a = read("audit.json")
    groups = a["searches"]
    require(len(groups) == len(a["scans"]) == 41, "audited searches")
    for g, (size, accepted, digest) in zip(groups, a["scans"], strict=True):
        require(g["count"] >= 101 and 0 < accepted <= size <= 101, "audited trials")
        hashes([digest, g["root"], g["after"], *g["columns"]], 6)
    require(set(a["calls"]) == {GRID, REF, SIG} and a["calls"][GRID] > 3000, "audited dispatch")
    require(sum(a["calls"].values()) == sum(g["count"] for g in groups), "audit counts")
    require(a["calls"][REF] == 82 and len(a["facts"]) == 2, "reference coverage")
    hashes([a["native"], a["stdout"]], 2)
    return sum(a["calls"].values()), sum(t[1] for t in a["scans"])


def scale(tier, record, direct=False):
    n, m = scaling.SIZES[tier]
    require(record["tier"] == tier and record["shape"] == [n, m, scaling.COUNT], "shape")
    host = record["host"]
    require(host["revision"] == SCALE_REVISION and record["job"] == SCALE_JOB, "scaling job")
    require(
        host["python"] == "3.12.16" and len(host["cpus"]) == 1 and host["environment"] == ENV,
        "scaling runtime",
    )
    require(
        host["schedule"] == matched.sha(HERE.parent / "development275/schedule.py"), "schedule file"
    )
    require(record["packages"] == ["2.2", "2.5.5", "1.18.1"], "packages")
    require(
        record["files"] == {p: matched.sha(HERE / p) for p in ("scaling.py", "SCALING.md")},
        "study files",
    )
    require(record["source"] == matched.sha(scaling.SOURCE), "data source")
    plan, x = scaling.inputs(tier)
    require(record["inputs"] == scaling.state(plan, x), "reconstructed grid")
    hashes([record["native"], record["expected"]], 2)
    positive([record["peak_kib"]])
    for row, order in zip(record["records"], scaling.ORDERS, strict=True):
        require(row["order"] == order and row["samples"].keys() == set(order), "scaling order")
        for wall, cpu, digest in row["samples"].values():
            positive([wall, cpu])
            require(digest == record["expected"], "statistics and significance")
    if direct:
        import numpy as np

        from rastropy import _gammapy_grid as grid

        expected = scaling.reference(plan, x)
        target = np.lib.introspect.opt_func_info(func_name="^log$", signature="float64")
        name = target["log"]["dd"]["current"]
        mode = {"X86_V4": "native", "X86_V3": "portable"}[name]
        archived = read("replay-host.json")[mode]["cases"][tier]
        require(scaling.digest(expected) == archived["scalar"], "scalar replay " + name)
        entries = grid.prepare(plan, x, float(x[0]), expected[0, 0])
        require(entries is not None and len(entries) == len(x), "grid declined")
        output = np.asarray([entries[float(v)] for v in x])
        require(scaling.digest(output) == scaling.digest(expected), "fresh grid")
        require(record["inputs"] == scaling.state(plan, x), "mutation")
        print(tier, n * m * len(x), "trial-bin combinations verified", flush=True)


def replays(git):
    import numpy as np

    first = read("audit.json")
    second = read("replay-stream.json")
    old, new = first.pop("sources"), second.pop("sources")
    require(first == second, "streamed search observations")
    code = "src/rastropy/_gammapy_grid.py"
    require(
        old.keys() == new.keys() and {p for p in old if old[p] != new[p]} == {code},
        "streamed files",
    )
    if git:
        blob = subprocess.check_output(["git", "show", f"{SCALE_REVISION}:{code}"], cwd=ROOT)
        require(hashlib.sha256(blob).hexdigest() == new[code], "streamed source")
    versions = read("replay-host.json")
    versions["local"] = read("replay-local.json")
    require(versions["native"]["host"] == versions["portable"]["host"], "same host")
    require(versions["native"]["binary"] == versions["portable"]["binary"], "same build")
    for key, target in (("native", "X86_V4"), ("portable", "X86_V3"), ("local", "X86_V3")):
        record = versions[key]
        require(record["run"] == (None if key == "local" else "50251298575"), "replay job")
        require(
            record["host"]["revision"] == "fb7d9dbc97edb24686613631722176ea8592963f",
            "replay source",
        )
        require(record["dispatch"]["log"]["dd"]["current"] == target, "NumPy dispatch")
        disabled = "X86_V4,AVX512_ICL,AVX512_SPR" if key == "portable" else None
        require(record["disabled"] == disabled, "CPU restriction")
        require(
            record["files"] == {p: matched.sha(HERE / p) for p in ("replay.py", "scaling.py")},
            "replay code",
        )
        require(record["cases"].keys() == scaling.SIZES.keys(), "all tiers")
        for tier, case in record["cases"].items():
            data = read(f"scale-{tier}.json")
            require(case["inputs"] == data["inputs"], "response")
            a = np.frombuffer(bytes.fromhex(case["data"]), dtype="<f8").reshape(100, 2)
            require(case["grid"] == case["scalar"] == scaling.digest(a), "scalar and grid bytes")
            if key == "native":
                require(case["grid"] == data["expected"], "hosted measurement")
    require(versions["local"]["cases"] == versions["portable"]["cases"], "local X86_V3")
    for tier in scaling.SIZES:

        def bits(k):
            h = versions[k]["cases"][tier]["data"]
            return np.frombuffer(bytes.fromhex(h), dtype="<i8").reshape(100, 2)

        diff = bits("native") - bits("portable")
        expected = np.zeros_like(diff)
        if tier == "crab":
            expected[87, 0] = 1
        require(np.array_equal(diff, expected), "observed CPU difference")
    print(
        "Each grid matched its scalar reference. CPU targets differed by one ULP in one statistic."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--direct", action="store_true", help="repeat all four grids with Gammapy")
    args = parser.parse_args()
    files = read("digests.json")
    require(
        set(files)
        == {
            "audit.json",
            "replay-host.json",
            "replay-local.json",
            "replay-stream.json",
            *(f"slot{i}.json" for i in range(8)),
            *(f"scale-{tier}.json" for tier in scaling.SIZES),
        },
        "archive",
    )
    for path, digest in files.items():
        require(matched.sha(HERE / path) == digest, path)
    pinned = read("slot0.json")["info"]["sources"]
    repo = sources()
    require(repo.keys() == pinned.keys(), "source list")
    audited = read("audit.json")["sources"]
    require(all(audited[p] == pinned[p] for p in audited.keys() & pinned.keys()), "audit revision")
    # The audit imported these helpers before their test teardown was fixed.
    observer = "tests/test_gammapy_sensitivity.py"
    require(
        audited[observer] == "97f217526565deb0de72d7a279bfe60ba70d5bff6050e9345eda60146d5f086e",
        observer,
    )
    for path, digest in (pinned | audited).items():
        if path != observer and path.startswith(("docs/", "tests/")):
            require(matched.sha(ROOT / path) == digest, path)
        if args.git and (path in pinned or path == observer):
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == digest, path)
    for block in (matched.ORDERS[:4], matched.ORDERS[4:]):
        require(
            all(set(column) == set(matched.ROLES) for column in zip(*block, strict=True)),
            "position",
        )
        pairs = Counter(pair for order in block for pair in zip(order, order[1:]))
        require(len(pairs) == 12 and set(pairs.values()) == {1}, "pairs")
    rejected = 0
    for i in range(8):
        doc = read(f"slot{i}.json")
        validate(doc, i, pinned)
        rejected += reject(doc, i, pinned)
    replays(args.git)
    for tier in scaling.SIZES:
        scale(tier, read(f"scale-{tier}.json"), args.direct)
    trials, points = audit()
    print(f"Verified 64 complete tutorial visits and rejected {rejected} altered records.")
    print(f"State audit covered {trials} trials, including {points} scalar cross-checks.")


if __name__ == "__main__":
    main()
