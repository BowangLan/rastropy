"""Rebuild each matched comparison without using benchmark summaries."""

import argparse
import json

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.record_checks import git_sources, paired
from docs.benchmarks.sparse_dispatch import study
from docs.benchmarks.sparse_dispatch.study import ARM, HERE, PAIRS, SEED
from docs.benchmarks.variability import verify as earlier
from docs.benchmarks.variability.study import CLOCKS, LENGTHS, SIZES

PROJECT = "https://github.com/BowangLan/rastropy"
REVISION = "282d7c7ab518daa4b544e36a3b1893454c7a4a98"
RUN = 50680292237
JOBS = {"medium": 156384087163, "large": 156384087239, "super": 156384086875}
HASHES = {
    "medium": "3d75e7bf014d8bd3e80627836f991a1517fd38729ad85d85ece568d908cdd50f",
    "large": "a1e9c4952fe0036181397c5f5d9c2ab65ef94238670c7d5ab4c91fd1bb1c1172",
    "super": "b97aaed3ab8bbe43e285ba2def7e56486038964902bf6b514f28e0140c35fa96",
}
SOURCE = dict(
    files=335, combined="ab14f91ab0a3588b59d4c3d9ae688ae87ae3c0cd69149cf1a99a6eb3db3596f7"
)
CURRENT = "75563f71f31f4d0eaba716792fdc962864bb88ea676ee92259645f744b4b3f74"


def verify_git():
    paths = (HERE / "sources.txt").read_text().splitlines()
    used = git_sources(REVISION, study.FILES, paths)
    require(dict(files=len(used), combined=digest(canonical(used))) == SOURCE, "source identity")
    require(used[study.DISPATCH] == CURRENT, "changed current file")
    before = git_sources(
        study.BASELINE, ("Cargo.lock", "Cargo.toml", "build.rs", "uv.lock", "pyproject.toml"), paths
    )
    require(before[study.DISPATCH] == study.EARLIER, "changed earlier file")
    require([k for k, v in before.items() if used[k] != v] == [study.DISPATCH], "source drift")
    for name in study.FILES:
        if name.startswith(("docs/", "examples/")):
            require(sha(ROOT / name) == used[name], name)


def check_result(doc, tier):
    study.verify(doc)
    require(doc["tier"] == tier and doc["run"] == str(RUN) and doc["attempt"] == "1", "hosted run")
    require(doc["host"]["revision"] == REVISION and doc["sources"] == SOURCE, "code")
    require(doc["host"]["model"] and doc["host"]["platform"].startswith("Linux-"), "CPU or OS")
    require(doc["dispatch"]["current"] == CURRENT, "dispatcher")
    template = earlier.visits(earlier.FROZEN)
    require(sha(earlier.FROZEN) == study.survey.SHA, "NEOWISE data")
    expected = earlier.batch_hash(template[:3]).hex()
    require(doc["workers"]["stock"]["template"] == expected, "template")


def read(tier):
    raw = (HERE / f"{tier}.json").read_bytes()
    require(digest(raw) == HASHES[tier], "raw measurement digest")
    doc = json.loads(raw)
    require(canonical(doc) + b"\n" == raw, "noncanonical record")
    check_result(doc, tier)
    return doc


def analyze(doc, length=None):
    frames = doc["rounds"][1:]
    ids = tuple(range(len(LENGTHS))) if length is None else (LENGTHS.index(length),)
    samples = []
    counts = []
    for frame in frames:
        draw = {}
        for arm in ARM:
            values = frame["arms"][arm]["timings"]
            draw[arm] = {c: sum(values[i][j] for i in ids) for j, c in enumerate(CLOCKS)}
        samples.append(draw)
        counts.extend(frame["outcome"]["counts"][i] for i in ids)
    size = SIZES[doc["tier"]][0] * len(counts)
    totals = {
        key: np.sum([c[key] for c in counts], axis=0).tolist()
        for key in ("edges", "split", "flag", "hit")
    }
    totals["n"] = [size // 4] + [size // 20] * 15
    return dict(
        size=size,
        draws=len(samples),
        # Preserve every matched draw. Replicate ratios in the explorer
        # use these integer nanoseconds before any display rounding.
        samples=[[row[a][k] for k in CLOCKS for a in ARM] for row in samples],
        counts=totals,
        seconds={a: {c: sum(s[a][c] for s in samples) / 1e9 for c in CLOCKS} for a in ARM},
        mib={a: max(f["arms"][a]["kib"] for f in frames) / 1024 for a in ARM},
        pairs={
            p: {clock: paired(samples, SEED, keys, clock) for clock in CLOCKS}
            for p, keys in PAIRS.items()
        },
    )


def summary(doc):
    group = {"all": analyze(doc)}
    group.update({str(n): analyze(doc, n) for n in LENGTHS})
    return dict(host=doc["host"]["model"], groups=group, clocks=list(CLOCKS), arms=list(ARM))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="verify the two revisions")
    p.add_argument("--inputs", action="store_true", help="independently replay the simulation")
    p.add_argument("--solve", action="store_true", help="replay with installed Rastropy")
    p.add_argument("tiers", nargs="*")
    a = p.parse_args()
    if a.git:
        verify_git()
    for key in a.tiers or JOBS:
        data = read(key)
        if a.inputs or a.solve:
            earlier.reconstruct(data, a.solve)
        record = analyze(data)
        print(key, record["size"], record["counts"]["edges"])
        for pair, clocks in record["pairs"].items():
            r = clocks["wall"]
            print(pair, r["decision"], r["ratio"])
