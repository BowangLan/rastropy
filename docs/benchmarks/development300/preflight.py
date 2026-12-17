"""Collect or check the local unscored stock/current pairs, one pair per task."""

import argparse
from pathlib import Path

from audit import baseline, dispatch, hashed
from study import GUIDES, METHODS, RUNTIME, TASKS, digest, encode, read, require


def collect(folder):
    return {
        task: {arm: read(folder / f"pre-{task}-{arm}.json") for arm in ("stock", "current")}
        for task in TASKS
    }


def check(local, hosted=None):
    require(set(local) == set(TASKS), "preflight tasks")
    differences = {}
    builds = set()
    for task, pair in local.items():
        require(set(pair) == {"stock", "current"}, "preflight arms")
        cases = ("guide",) if task in GUIDES else METHODS
        for arm, v in pair.items():
            binary = v["binary"]
            require(
                v["versions"] == RUNTIME
                and v["arm"] == arm
                and v["gate"] is True
                and set(v["rows"]) == set(cases),
                "preflight metadata",
            )
            if arm == "stock":
                require(binary is None, "unexpected stock import")
            else:
                require(hashed(binary), "preflight binary")
                builds.add(binary)
            for name, row in v["rows"].items():
                require(
                    row["restored"] is True and row["digest"] == digest(row["observed"]),
                    "preflight row",
                )
                baseline(task, name, row["observed"])
                dispatch(task, name, arm, True, row["dispatch"])
        for name in cases:
            value = pair["stock"]["rows"][name]["observed"]
            require(value == pair["current"]["rows"][name]["observed"], "local mismatch " + task)
            if hosted is not None:
                other = hosted[task]["baseline"][name]
                differences[(task, name)] = sorted(
                    k for k in value.keys() | other.keys() if value.get(k) != other.get(k)
                )
    require(len(builds) == 1, "preflight binary changes")
    return differences


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = collect(args.folder)
    check(data)
    with args.output.open("xb") as stream:
        stream.write(encode(data) + b"\n")
