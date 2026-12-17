"""Check the hosted measurements before summarizing any speed ratio."""

import argparse
import hashlib
import subprocess
import sys
from copy import deepcopy

from study import CASES, HERE, ROOT, STATIC, manifest, orders, require, sha, transit

sys.path.insert(0, str(HERE.parent / "development278"))
import report as prior  # noqa: E402

REVISION = "12278a06d96f08132df250e26a05e3b818fc6f0c"
TASKS = ("kepler", "tables")
SIZE = dict(zip(CASES, (102, 2816, 306, 1639, 31446, 69302, 546856), strict=True))
WARNINGS = dict(zip(CASES, (0, 0, 0, 9, 72, 153, 21), strict=True))


def expected_calls(parsed=0, original=0, fresh=0, reuse=0):
    counts = {
        "units.parse|rust|generic": parsed,
        "units.parse|astropy|reference": original,
        "units.suggest|rust|character bound": fresh,
        "units.suggest|rust|same registry": reuse,
    }
    return {k: v for k, v in counts.items() if v}


ALL = expected_calls(0, 153, 3, 150)
CALLS = {
    "literals": expected_calls(60, 14, 2, 12),
    "valid": expected_calls(1920),
    "headers": ALL,
    "quarter": expected_calls(0, 9, 3, 6),
    "eight": expected_calls(0, 72, 3, 69),
    "seventeen": ALL,
    "sdss": expected_calls(0, 21, 1),
}


def archived_sources(record, git):
    # Validate the experiment against the measured commit even after production
    # code moves forward. Shallow CI verifies the pinned records and study files.
    expected = manifest()
    sources = record["sources"]
    require(
        set(sources) == set(expected) and all(map(prior.hex_digest, sources.values())), "manifest"
    )
    for key in STATIC:
        name = str((HERE / key).relative_to(ROOT))
        require(sources[name] == expected[name], "study file " + key)
    if git:
        for name, digest in sources.items():
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(hashlib.sha256(raw).hexdigest() == digest, "input " + name)


def common(record, task):
    require(record["task"] == task and record["complete"] is True, "incomplete")
    host = record["host"]
    require(
        host["environment"] == prior.ENV
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0
        and host["python"] == prior.VERSIONS[0]
        and host["revision"] == REVISION
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and host["model"]
        and host["platform"],
        "host or runtime",
    )
    native = record["native"]
    require(
        set(native) == set(transit.ENGINES)
        and len(set(native.values())) == 1
        and all(map(prior.hex_digest, native.values()))
        and prior.hex_digest(record["wheel"]),
        "build identity",
    )


def tables(record):
    reference = record["rounds"][0]["samples"]["stock"]["rows"]
    seen = set()
    require(len(record["rounds"]) == len(orders()), "missing rounds")
    for i, (group, order) in enumerate(zip(record["rounds"], orders(), strict=True)):
        samples = group["samples"]
        require(
            group["index"] == i and group["order"] == order and set(samples) == set(order),
            "table order",
        )
        for arm, visit in samples.items():
            current = arm == "current"
            require(
                visit["arm"] == arm
                and visit["gate"] is (i == 0)
                and visit["versions"] == prior.VERSIONS[1:]
                and visit["cpus"] == record["host"]["cpus"]
                and visit["native"] == (record["native"][arm] if current else None)
                and prior.positive(visit["rss"])
                and set(visit["rows"]) == set(CASES),
                "worker",
            )
            clocks = []
            for name, row in visit["rows"].items():
                digest = row["sha256"]
                require(
                    prior.hex_digest(digest)
                    and digest == reference[name]["sha256"]
                    and row["restored"] is True
                    and row["size"] == SIZE[name]
                    and row["warnings"] == WARNINGS[name]
                    and row["failures"] == (14 if name == "literals" else 0),
                    "result " + name,
                )
                require(row["calls"] == (CALLS[name] if current and i == 0 else {}), "dispatch")
                require(prior.positive(row["cpu"]) and prior.positive(row["wall"]), "clock")
                clocks.append((row["cpu"], row["wall"]))
            key = tuple(sorted(clocks))
            require(key not in seen, "repeated series of clocks")
            seen.add(key)


def audit(records, git=False):
    require(set(records) == set(TASKS), "task list")
    for task, record in records.items():
        common(record, task)
    a, b = (records[k] for k in TASKS)
    require(a["sources"] == b["sources"], "mixed source")
    archived_sources(a, git)
    tables(b)
    same = prior.check_notebook(a, prior.read(prior.PRIOR))
    for i, group in enumerate(a["rounds"]):
        metadata = group["unit_parsing"]
        require(
            metadata["restored"] is True
            and metadata["counts"] == (expected_calls(108, 153, 3, 150) if i == 0 else {}),
            "notebook parser counts",
        )
    return same


def load():
    pins = prior.read(HERE / "pins.json")
    require(set(pins) == set(TASKS), "record set")
    records = {}
    for task in TASKS:
        path = HERE / (task + ".json")
        require(sha(path) == pins[task], "pin " + task)
        records[task] = prior.read(path)
    return records


def rejection_checks(records):
    # Exercise the structural checks independently of the archive hashes.
    sample = ["tables", "rounds", 1, "samples", "current"]
    case = sample + ["rows", "seventeen"]
    group = ["kepler", "rounds", 2]
    changes = [
        (["kepler", "native", "current"], "f" * 64),
        (["tables", "host", "cpus"], [0, 1]),
        (["tables", "complete"], False),
        (["tables", "rounds", 0, "samples", "current", "rows", "quarter", "calls"], {}),
        (sample + ["gate"], True),
        (sample + ["arm"], "stock"),
        (sample + ["rss"], -1),
        (case + ["sha256"], "1" * 64),
        (case + ["warnings"], 0),
        (case + ["wall"], 0),
        (case + ["restored"], False),
        (case + ["calls"], ALL),
        (group + ["order"], []),
        (group + ["checks"], {}),
        (group + ["samples", "previous", "cell_wall_ns", "cell-08"], 1),
        (group + ["unit_parsing", "counts"], ALL),
        (["kepler", "rounds", 0, "unit_parsing", "counts"], {}),
    ]
    for path, bad in changes:
        copy = deepcopy(records)
        value = copy
        for key in path[:-1]:
            value = value[key]
        value[path[-1]] = bad
        try:
            audit(copy)
        except ValueError:
            continue
        raise AssertionError(path)
    print(len(changes), "corruptions rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true", help="also verify historical input bytes")
    data = load()
    print("Historical observation digest repeats", audit(data, parser.parse_args().git))
    rejection_checks(data)
