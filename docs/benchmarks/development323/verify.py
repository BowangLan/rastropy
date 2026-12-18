"""Check campaign identity, order, per-arm clocks, full-shard parity and mutations."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy

from measure import ARMS, EVENT, HERE, INPUT, ROOT, TEXT, TIERS, require, sha, sources, validate

from docs.benchmarks.development275.schedule import ENV, orders
from scripts.position_charts import SIZES, read

REVISION = "41b8eb1fd0656686da36aa2a20b863c1273e7734"
RUN = "50254710669"


def digest(s):
    require(re.fullmatch("[0-9a-f]{64}", s), "SHA-256")


def observation(obs, n):
    require(set(obs) == {"ra", "dec", "l", "b", "file"}, "observable set")
    for axis in ("ra", "dec", "l", "b"):
        data = obs[axis]
        cls = "Longitude" if axis in ("ra", "l") else "Latitude"
        require(data == dict(cls=cls, unit="deg", dtype="<f8", n=n, digest=data["digest"]), axis)
        digest(data["digest"])
    digest(obs["file"])


def check_size(doc, tier):
    n, blocks = TIERS[tier]
    require(SIZES[tier] == n and doc["tier"] == tier and doc["run"] == RUN, "run")
    require(doc["text"] == TEXT[tier] and doc["input"] == INPUT, "input")
    env = doc["host"]
    require(env["revision"] == REVISION and env["environment"] == ENV, "environment")
    require(len(env["cpus"]) == 1 and env["python"] == "3.12.16", "runtime")
    require(env["schedule"] == sha(HERE.parent / "development275/schedule.py"), "scheduler")
    digest(doc["native"])
    records = doc["records"]
    require(len(records) == 1 + blocks * 4, "round count")
    stock = records[0]["arms"]["stock"]
    observation(stock["observed"], n)
    for i, (r, order) in enumerate(zip(records, [list(ARMS), *orders(ARMS, blocks)], strict=True)):
        require(list(r["arms"]) == order == r["order"], "order")
        for a in order:
            validate(r["arms"][a], stock, a, doc["native"], i == 0)


def challenge(doc, tier):
    mutations = [
        (("host", "revision"), "other"),
        (("tier",), "unknown"),
        (("records", 0, "order"), []),
        (("records", 0, "arms", "current", "calls"), {}),
        (("records", 1, "arms", "numeric", "observed", "dec", "digest"), "0" * 64),
        (("records", 2, "arms", "current", "observed", "file"), "0" * 64),
        (("records", 3, "arms", "control", "binary"), doc["native"]),
        (("records", 4, "arms", "stock", "ns", "constructor", 0), 0),
        (("records", 5, "arms", "current", "ns", "total", 1), 1),
        (("records", 6, "arms", "current", "peak_kib"), -1),
        (("records", 7, "arms", "current", "observed", "l", "unit"), "rad"),
        (("records",), doc["records"][:-1]),
    ]
    for path, value in mutations:
        bad = deepcopy(doc)
        o = bad
        for k in path[:-1]:
            o = o[k]
        o[path[-1]] = value
        try:
            check_size(bad, tier)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(mutations)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((HERE / "digests.json").read_bytes())
    require(set(manifest) == {"full.json", *(f"{tier}.json" for tier in TIERS)}, "coverage")
    for name, expected in manifest.items():
        require(sha(HERE / name) == expected, name)
    files = read("medium")["sources"]
    require(set(files) == set(sources()), "input files")
    for path, expected in files.items():
        if args.git:
            data = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(hashlib.sha256(data).hexdigest() == expected, path)
        if path.startswith("docs/benchmarks/development323/"):
            require(sha(ROOT / path) == expected, path)
    total = probes = 0
    for tier in TIERS:
        doc = read(tier)
        require(doc["sources"] == files, "source identity")
        check_size(doc, tier)
        probes += challenge(doc, tier)
        total += len(doc["records"]) * 4
    full = read("full")
    require(full["input"] == INPUT and full["text"] == TEXT["full"], "complete list")
    require(full["versions"] == dict(astropy="7.2.4", numpy="2.5.5"), "full versions")
    obs = full["checks"]["stock"]["observed"]
    observation(obs, 899259)
    for arm in ("stock", "current", "numeric"):
        require(
            full["checks"][arm] == dict(calls={EVENT: 1} if arm == "current" else {}, observed=obs),
            "full replay",
        )
    print(
        total,
        "matched visits including warmup,",
        probes,
        "rejected mutations and 899,259 positions",
    )


if __name__ == "__main__":
    main()
