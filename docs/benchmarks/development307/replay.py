"""Audit a second set of same-machine traces and compare two stock controls."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from verify import (
    BLOCKS,
    COUNTS,
    HERE,
    VERSIONS,
    batches,
    canonical,
    check_gate,
    digest,
    events,
    read,
    require,
    sha,
    valid,
)

ROLES = ("stock", "previous", "current")
SETTINGS = ("default", "limited")


def profile(meta):
    require(meta["source"] == sha(HERE / "reference.py"), "control script")
    require(meta["records"].keys() == BLOCKS.keys(), "control sizes")
    require(len(meta["host"]["cpus"]) == 1, "affinity")
    for tier, entry in meta["records"].items():
        doc = read(tier)
        require(entry["files"] == doc["files"], "catalogue")
        for mode in SETTINGS:
            row = entry[mode]
            require(row["versions"] == VERSIONS, "versions")
            require(row["kept"] == COUNTS[tier][2], "threshold")
            require(valid(row["umath"]) and len(row["arrays"]) == 4, "stock arrays")
            for index, h in enumerate(row["arrays"]):
                require(
                    valid(h) and (index == 1 or h == doc["gate"]["match"][index + 2][-1]), "match"
                )
        require(not entry["limited"]["features"], "CPU override")


def check(report):
    local, remote = report["local"], report["public"]
    for meta in (local, remote):
        profile(meta)
    require(local["host"]["model"] != remote["host"]["model"], "host diversity")
    require(report["tiers"].keys() == BLOCKS.keys(), "trace sizes")
    count = 0
    for tier, entry in report["tiers"].items():
        doc = read(tier)
        matched = [
            k
            for k in SETTINGS
            if remote["records"][tier][k]["arrays"][1] == doc["gate"]["match"][3][-1]
        ]
        require(matched and entry["matches"] == matched, "independent stock reproduction")
        base = local["records"][tier]["default"]
        require(
            all(
                side["records"][tier][mode]["umath"] == base["umath"]
                for side in (local, remote)
                for mode in SETTINGS
            ),
            "NumPy binary",
        )
        require(
            0 <= entry["max_ulp"] <= 2 and 0 <= entry["max_deg"] <= 2**-52, "observed stock spread"
        )
        require(0 < entry["changed"] <= COUNTS[tier][0], "changed rows")
        require(set(entry["workers"]) == set(ROLES), "processes")
        gate = deepcopy(doc["gate"])
        gate["match"][3][-1] = base["arrays"][1]
        tokens = check_gate(tier, gate)
        for arm in ROLES:
            row = entry["workers"][arm]
            require(row["inputs"] == doc["processes"]["stock"]["inputs"], "trace inputs")
            require(row["versions"] == VERSIONS, "trace versions")
            require(
                row["binary"] is None if arm == "stock" else valid(row["binary"]), "trace binary"
            )
            require(row["observations"] == tokens, "trace gate")
            require(row["samples"].keys() == tokens.keys(), "trace cases")
            for key, n in batches(tier).items():
                group = row["samples"][key]
                require(len(group) == n, "trace batch")
                for j, sample in enumerate(group):
                    require(
                        sample == [tokens[key], events(arm, key, j)], "trace values and dispatch"
                    )
                    count += 1
        require(
            entry["workers"]["current"]["binary"] != entry["workers"]["previous"]["binary"],
            "builds",
        )
    require(count == 57, "traces")


def collect(local, remote, traces):
    import numpy as np

    def control(folder):
        return json.loads((folder / "reference.json").read_bytes())

    report = dict(local=control(local), public=control(remote), tiers={})
    for tier in BLOCKS:
        doc = read(tier)
        values = []
        for folder, meta in ((local, report["local"]), (remote, report["public"])):
            a = np.load(folder / f"{tier}.npy", allow_pickle=False)
            require(
                a.dtype == np.float64
                and a.shape == (COUNTS[tier][0],)
                and np.isfinite(a).all()
                and not np.signbit(a).any(),
                "non-negative separations",
            )
            require(digest(a) == meta["records"][tier]["default"]["arrays"][1], "stock bytes")
            values.append(a)
        a, b = values
        entry = report["tiers"][tier] = dict(
            matches=[
                k
                for k in SETTINGS
                if report["public"]["records"][tier][k]["arrays"][1] == doc["gate"]["match"][3][-1]
            ],
            changed=int(np.count_nonzero(a != b)),
            max_ulp=int(np.max(np.abs(a.view("i8") - b.view("i8")))),
            max_deg=float(np.max(np.abs(a - b))),
            workers={},
        )
        for arm in ROLES:
            row, records = map(json.loads, (traces / tier / f"{arm}.log").read_bytes().splitlines())
            row["observations"] = {k: digest(canonical(v["evidence"])) for k, v in records.items()}
            row["samples"] = {
                k: [[s["output"], s["calls"]] for s in v["samples"]] for k, v in records.items()
            }
            entry["workers"][arm] = row
    check(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", type=Path, nargs=3, metavar=("LOCAL", "PUBLIC", "TRACES"))
    args = parser.parse_args()
    if args.collect:
        print(canonical(collect(*args.collect)).decode())
    else:
        report = json.loads((HERE / "replay.json").read_bytes())
        check(report)
        profile_data = json.loads((HERE / "profile.json").read_bytes())
        current = report["tiers"]["large"]["workers"]["current"]
        times = profile_data["seconds"]
        require(
            profile_data["match"] == current["observations"]["match"]
            and profile_data["binary"] == current["binary"]
            and profile_data["calls"] == 3
            and 0 < times["offsets"] < times["associate"] < times["total"]
            and times["offsets"] + times["associate"] <= times["total"],
            "profile",
        )
        print("Verified both stock controls and 57 trace comparisons")
