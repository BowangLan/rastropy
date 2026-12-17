"""Validate the archived observations, schedules, dispatch and clocks."""

import argparse
import hashlib
import re
import subprocess
from copy import deepcopy

from study import (
    GUIDES,
    HERE,
    METHODS,
    ROOT,
    RUNTIME,
    SHAPES,
    STATIC,
    TASKS,
    arms,
    digest,
    files,
    manifest,
    orders,
    read,
    require,
    schedule,
    sha,
)

REVISION = "10b4d1cd4f6e3cc90bbe61ce3e6c61273f763411"
FINITE = {"medium": (489516, 2161), "large": (5085000, 19571), "super": (8572500, 17860)}
SOURCE_PIXELS = {
    "medium": "f12d1069843018864bd799c10105b652543e16ac5972b3279ff23ef7e6c1f771",
    "large": "893b902d739c8844d28db4bc74e29e6269bec372fa30c846f34b0825ff9a8b97",
    "super": "8634d6f89a26eed5a402fc490de94df19a6628a69ca93c4b83c8b0c260c0ab17",
}


def hashed(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def positive(x):
    return type(x) is int and x > 0


def sources(man, git):
    local = manifest()
    require(set(man) == set(local) and all(map(hashed, man.values())), "source list")
    for name in STATIC:
        key = str((HERE / name).relative_to(ROOT))
        require(local[key] == man[key], "experiment " + name)
    if git:
        for key, expected in man.items():
            data = subprocess.check_output(["git", "show", REVISION + ":" + key], cwd=ROOT)
            require(hashlib.sha256(data).hexdigest() == expected, "source " + key)


def baseline(task, name, obs):
    from compare import verify_observation

    if task in GUIDES:
        mapped = task == "hhli"
        verify_observation(obs, mapped)
        # The local stock renderer also emitted warnings inside do_format.
        # Check the exact ordered list within a job via the observation digest.
        wcs = [text for kind, text in obs["warnings"] if kind == "WCSWarning"]
        require(
            hashed(obs["stdout"])
            and len(wcs) == 2
            and all("Slicing across a celestial axis" in text for text in wcs),
            "streams",
        )
        require(all(hashed(p["c_order"]) and p["shape"][2] == 4 for p in obs["plots"]), "plots")
        require(
            obs["cube"]["values"]["c_order"] == SOURCE_PIXELS["super"]
            and obs["sub_cube_slab"]["values"]["c_order"] == SOURCE_PIXELS["medium"],
            "cube",
        )
        return
    raw = obs["input"]
    shape = SHAPES[task]
    valid, width = FINITE[task]
    require(
        raw["shape"] == shape
        and raw["finite"] == valid
        and raw["dtype"] == ">f4"
        and raw["c_order"] == SOURCE_PIXELS[task],
        "data volume",
    )
    require(
        obs["closed"] is True and not obs["warnings"] and obs["validated"] is True, "FITS and WCS"
    )
    expected = [["_pix_cen", []], ["_pix_size_slice", [0]]]
    require(obs["cached"] == (expected[::-1] if name == "slice" else expected), "method cache")
    require(len(obs["products"]) == 3, "three products")
    area = shape[1] * shape[2]
    for i, item in enumerate(obs["products"]):
        values, mask = item["values"], item["mask"]
        require(
            values["type"] == "Projection"
            and values["dtype"] == "<f8"
            and values["unit"] == ("K km / s" if i == 0 else "km / s")
            and values["finite"] == (width if i == 2 else area)
            and values["shape"] == mask["shape"] == shape[1:]
            and mask["dtype"] == "|b1"
            and values["strides"] == [8 * shape[2], 8]
            and positive(item["flags"])
            and all(map(hashed, [values["c_order"], mask["c_order"], item["header"], item["wcs"]]))
            and f"'moment_order': {i}" in item["meta"]
            and f"'moment_method': '{name}'" in item["meta"],
            "projection state",
        )


def dispatch(task, name, arm, gate, calls):
    if not gate or arm in ("stock", "control"):
        require(calls == [], "unexpected instrumentation")
        return
    require(all(positive(n) for _, _, _, n in calls), "counts")
    moment = "cube" if name in ("guide", "auto") else name
    n = 2 if task in GUIDES else 3
    target = [[f"spectral_cube.moment_{moment}wise", "rust", str(i), 1] for i in range(n)]
    actual = [r for r in calls if r[0].startswith("spectral_cube.")]
    require(actual == (target if arm == "current" else []), "moment dispatch")
    if task in GUIDES:
        older = {op: count for op, route, _, count in calls if route == "rust"}
        require(
            older.get("Quantity.stack") == (151 if task == "hhli" else 73)
            and older.get("fits.header") == (71 if task == "hhli" else 53),
            "existing scopes",
        )
    else:
        require(actual == calls, "extra route")


def record(task, data):
    host = data["host"]
    require(
        data["task"] == task and data["complete"] is True and data["inputs"] == files(task), "job"
    )
    require(
        host["environment"] == schedule.ENV
        and host["revision"] == REVISION
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and host["model"]
        and host["platform"]
        and host["python"] == RUNTIME[0]
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0,
        "host",
    )
    require(hashed(data["native"]) and hashed(data["wheel"]), "release identity")
    cases = ("guide",) if task in GUIDES else METHODS
    require(set(data["baseline"]) == set(cases), "missing baseline")
    ref = {}
    for name in cases:
        obs = data["baseline"][name]
        baseline(task, name, obs)
        ref[name] = digest(obs)
    seen = set()
    plan = orders(task)
    require(len(data["rounds"]) == len(plan), "missing rounds")
    for index, (group, order) in enumerate(zip(data["rounds"], plan, strict=True)):
        require(
            group["index"] == index
            and group["order"] == order
            and set(group["samples"]) == set(arms(task)),
            "order",
        )
        for arm, v in group["samples"].items():
            binary = data["native"] if arm in ("previous", "current") else None
            require(
                v["gate"] is (index == 0)
                and v["arm"] == arm
                and v["binary"] == binary
                and v["versions"] == RUNTIME
                and v["cpus"] == host["cpus"]
                and positive(v["rss"])
                and set(v["rows"]) == set(cases),
                "visit",
            )
            for name, row in v["rows"].items():
                require(
                    row["digest"] == ref[name] and row["restored"] is True, "product or restoration"
                )
                dispatch(task, name, arm, index == 0, row["dispatch"])
                times = row["ns"]
                require(all(map(positive, times.values())), "positive clock")
                if task in GUIDES:
                    require(
                        set(times) == {"hi", "map", "render_exit", "total"}
                        and times["hi"] + times["map"] + times["render_exit"] == times["total"],
                        "guide clock",
                    )
                else:
                    require(
                        set(times) == {"total", "cpu", "reductions"}
                        and times["total"] > times["reductions"],
                        "map clock",
                    )
                key = (name, tuple(sorted(times.items())))
                require(key not in seen, "duplicated record")
                seen.add(key)


def audit(data, git=False):
    require(set(data) == set(TASKS), "task set")
    man = data["tutorial"]["sources"]
    sources(man, git)
    for task, v in data.items():
        require(v["sources"] == man, "mixed sources")
        record(task, v)


def load():
    pins = read(HERE / "pins.json")
    require(set(pins) == set(TASKS), "archive list")
    out = {}
    for task, expected in pins.items():
        path = HERE / (task + ".json")
        require(sha(path) == expected, "archive " + task)
        out[task] = read(path)
    return out


def negatives(data):
    sample = ["rounds", 1, "samples", "current"]
    gate = ["rounds", 0, "samples", "current"]
    row = [*sample, "rows", "auto"]
    changes = [
        (["complete"], False),
        (["host", "cpus"], [0, 1]),
        (["host", "revision"], "0" * 40),
        (["rounds", 1, "order"], []),
        ([*sample, "gate"], True),
        ([*sample, "binary"], None),
        ([*sample, "versions"], []),
        ([*sample, "rss"], 0),
        (["baseline", "auto", "input", "finite"], 1),
        (["baseline", "auto", "validated"], False),
        (["baseline", "auto", "cached"], []),
        (["baseline", "auto", "products", 1, "values", "unit"], "m"),
        ([*row, "digest"], "e" * 64),
        ([*row, "restored"], False),
        ([*row, "ns", "reductions"], 2**62),
        ([*row, "ns", "cpu"], 0),
        ([*gate, "rows", "ray", "dispatch"], []),
        ([*row, "dispatch"], [["extra", "rust", "0", 1]]),
    ]
    extra = [
        (["baseline", "guide", "plots"], []),
        (["baseline", "guide", "closed_hhli"], False),
        ([*sample, "rows", "guide", "ns", "hi"], 1),
        ([*gate, "rows", "guide", "dispatch"], []),
    ]
    for task, edits in [("super", changes), ("hhli", extra)]:
        for path, bad in edits:
            bad_record = deepcopy(data[task])
            target = bad_record
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = bad
            try:
                record(task, bad_record)
            except ValueError:
                continue
            raise AssertionError(path)
    print(len(changes) + len(extra), "malformed records rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    records = load()
    audit(records, parser.parse_args().git)
    negatives(records)
    print(sum(len(g["samples"]) for d in records.values() for g in d["rounds"]), "visits checked")
