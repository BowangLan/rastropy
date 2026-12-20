"""Read public records, recompute checks and optionally regenerate the result files."""

import argparse
import json
import re
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.populations import archive, pruning
from docs.benchmarks.populations.study import (
    ARMS,
    CLOCKS,
    COUNTS,
    FILES,
    HERE,
    OBSERVED,
    SEED,
    SIMULATED,
    THRESHOLD,
    arms,
    verify,
)
from docs.benchmarks.populations.visit import load, signature, visit
from docs.benchmarks.record_checks import estimate, git_sources, paired

REVISION = "0e9b57207621d33ce7bc39fd45dfc9215ad8e384"
RUN = 50659093138
JOBS = {
    **dict.fromkeys(OBSERVED, 156317637072),
    **dict.fromkeys(SIMULATED, 156317637068),
    "gj1243": 156317636803,
}
PROJECT = "https://github.com/BowangLan/rastropy"
HASHES = {
    "excursion": "6f79ad7169249c175ccca8ce96dee71ad0b03c1497656cc7a1c6022799ae7294",
    "frequent": "30efb365ee0c5367d5f2ac184c18fb0e3239fa600b4af06fa9a8ed98a41d1b6a",
    "noise": "0b5c55e5deeb9b3c6bd41c7d4769d813005ac4eed7537d84c09608718356647f",
    "agn": "c043ae55055a1119b88b6df802df15934bf8ee7c3c6fbf6ed16bff801e8810d2",
    "binary": "e0da04344c0c552447d9c866228be9f15c93ea4134349b411bf33268ecfe415b",
    "flare": "dd050f1369f9d2e1f72a747053b07eec8264ab8103991b87a7b8947bff265471",
    "low": "dab65871ef313c3b7ef12c8d97c177987e6258014ec68ee67c4f9d7bcb433d61",
    "wise": "eef056a8ddd9a7bf19a3df93f2ab77f8654728f83ffc36cea281514048b45e0d",
    "xray": "9797f82c2cc7335092e58508b275d33b36273efa090005ae0043ce12d3cb1056",
    "gj1243": "b89902b5c5a58bff2afe797cd948b447f88c22dbc72ed213c3b89ddc0f063f01",
}


def verify_git():
    files = git_sources(REVISION, FILES, (HERE / "sources.txt").read_text().splitlines())
    for name in FILES:
        if name.startswith(("docs/", "examples/")):
            require(sha(ROOT / name) == files[name], name)
    return dict(files=len(files), combined=digest(canonical(files)))


def check_result(name, d):
    verify(d)
    require(name == d["case"] and name in COUNTS, "case")
    require(d["run"] == str(RUN) and d["attempt"] == "1", "run")
    h = d["host"]
    require(h["revision"] == REVISION and h["environment"] == ENV, "host")
    require(len(h["cpus"]) == 1 and h["python"] == "3.12.16", "pin")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule")
    build = d["workers"]["rust"]["build"]
    require(build["opt_level"] == "3" and build["kernel_threads"] == 1, "release")
    require(not build["debug_assertions"] and set(d["binaries"]) == {"wheel", "native"}, "build")
    mods = d["workers"]["stock"]["reference"]
    require(
        set(mods)
        == {
            "astropy.stats.bayesian_blocks",
            "numpy._core._multiarray_umath",
            "scipy.ndimage._nd_image",
        },
        "modules",
    )
    hashes = [*d["binaries"].values(), *mods.values(), d["sources"]["combined"]]
    for item in d["outcome"].values():
        hashes.extend(item[k] for k in ("edges", "candidates", "input", "ecsv") if k in item)
    require(all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes), "hash format")
    for arm in arms(name):
        peaks = [v["arms"][arm]["kib"] for v in d["rounds"]]
        require(peaks == sorted(peaks), "decreasing peak RSS")


def read(name):
    raw = (HERE / f"{name}.json").read_bytes()
    require(digest(raw) == HASHES[name], "hosted record")
    d = json.loads(raw)
    require(canonical(d) + b"\n" == raw, "encoding")
    check_result(name, d)
    return d


def replay(folder, d):
    import rastropy as rt
    from rastropy.stats import bayesian_blocks

    name = d["case"]
    require(archive.check(folder, name) == d["inputs"], "observations")
    before = signature(load(name, folder))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "result.ecsv"
        for method, expected in d["outcome"].items():
            blocks, api = (bayesian_blocks, rt) if method == "blocks" else (None, None)
            observed, _, _ = visit(folder, path, name, blocks, api, before)
            require(expected == observed, "output replay")


def analyze(d):
    name = d["case"]
    rows = [{k: v["timings"] for k, v in r["arms"].items()} for r in d["rounds"][1:]]
    result = dict(
        clocks={k: paired(rows, SEED, ARMS, k) for k in CLOCKS},
        peak={a: max(v["arms"][a]["kib"] for v in d["rounds"]) / 1024 for a in arms(name)},
        rounds=len(rows),
        outcome=d["outcome"],
    )
    if name in pruning.CASES:
        work = json.loads((HERE / "candidates.json").read_bytes())[name]
        for field in ("input", "edges", "blocks"):
            require(work[field] == result["outcome"]["blocks"][field], "predicted partition")
        possible = sum(work["possible"])
        visited = sum(work["visited"])
        require(0 < visited <= possible, "work count")
        result["work"] = dict(visited=visited, possible=possible, share=visited / possible)
    if name == "gj1243":
        # Threshold has its own repeat control but performs a different analysis.
        n = len(rows)
        idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
        result["threshold"] = {}
        for key in CLOCKS[:2]:
            a, b = (np.array([row[arm][key] for row in rows]) for arm in THRESHOLD)
            chk = estimate(a / b, idx)
            result["threshold"][key] = dict(
                seconds=float(median(a)) / 1e9,
                repeat=float(median(b)) / 1e9,
                check=chk,
                stable=chk[1] >= 0.95 and chk[2] <= 1.05,
            )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true")
    p.add_argument("--replay", type=Path, metavar="DATA")
    p.add_argument("cases", nargs="*")
    args = p.parse_args()
    identity = verify_git() if args.git else None
    for case in args.cases or COUNTS:
        doc = read(case)
        if identity is not None:
            require(doc["sources"] == identity, "measured source")
        if args.replay:
            replay(args.replay, doc)
        r = analyze(doc)
        print(case, r["rounds"], r["clocks"]["wall"]["decision"], r["clocks"]["wall"]["ratio"])
