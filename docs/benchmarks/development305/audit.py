"""Validate paired evidence and replay the protocol against both measured commits."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy

from study import (
    CACHE,
    CALLS,
    CASES,
    COLUMN,
    HERE,
    SOURCE,
    STATIC,
    VERSIONS,
    N,
    digest,
    orders,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

FIRST = "7087c0f13835cc0dc0a3b70dcd7e961f03067370"
FIRST_RUN = 50121398748
REVISION = "fdc123dfdf850d76a87e79d58cb538a1bf2215db"
RUN = 50122671684
TASKS = tuple(CASES)
WORKFLOW = ".github/workflows/julian-text.yml"


def read(path):
    return json.loads(path.read_bytes())


def hashed(v):
    return type(v) is str and re.fullmatch("[a-f0-9]{64}", v) is not None


def load(first=False):
    folder = HERE / "first" if first else HERE
    pins = read(folder / "pins.json")
    require(set(pins) == set(TASKS), "task list")
    data = {}
    for task in TASKS:
        path = folder / (task + ".json")
        require(sha(path) == pins[task], "record digest " + task)
        data[task] = read(path)
    return data


def check_array(a, dtype, n, stride, flags):
    require(a[:4] == [dtype, [n], [stride], flags] and hashed(a[4]), "array metadata")


def item(task, d, revision):
    require(d["task"] == task and d["complete"] is True and d["versions"] == VERSIONS, "job")
    host = d["host"]
    cpus = host["cpus"]
    require(
        host["environment"] == ENV
        and host["revision"] == revision
        and host["python"] == VERSIONS[0]
        and host["model"]
        and host["platform"].startswith("Linux")
        and host["schedule"] == d["sources"]["docs/benchmarks/development275/schedule.py"]
        and len(cpus) == 1
        and type(cpus[0]) is int
        and cpus[0] >= 0,
        "runtime",
    )
    require(hashed(d["native"]) and d["cache"] == CACHE and d["column"] == COLUMN, "provenance")
    n = CASES[task]
    wide = task == "unicode"
    # Byte prefixes and np.tile are views. The Unicode cast allocates.
    check_array(
        d["prepared"],
        "<U22" if wide else "|S22",
        n,
        88 if wide else 22,
        1287 if wide else 1283,
    )
    ref = d["reference"]
    require(ref["state"] == ["mjd", "utc", 3, "*", "*", True], "format state")
    require(ref["cache"] == [["jd", "str" if wide else "bytes", "astropy"]], "cache state")
    require(len(ref["parts"]) == len(ref["endpoints"]) == 2, "date parts")
    for part in ref["parts"]:
        check_array(part, "<f8", n, 8, 1287)
    check_array(ref["text"], "<U24" if wide else "|S24", n, 96 if wide else 24, 1287)
    require(hashed(ref["file"]) if task == "file" else ref["file"] is None, "file")
    answer = digest(ref)
    require(len(d["rounds"]) == 13, "round count")
    for i, (row, order) in enumerate(zip(d["rounds"], orders(), strict=True)):
        require(
            row["index"] == i and row["order"] == order and set(row["samples"]) == set(order),
            "schedule",
        )
        for arm, v in row["samples"].items():
            require(
                v["observed"] == answer and v["restored"] is True and v["warnings"] == [], "parity"
            )
            require(v["calls"] == (CALLS if i == 0 and arm == "current" else {}), "dispatch")
            for key in ("wall", "cpu", "rss_kib"):
                require(type(v[key]) is int and v[key] > 0, key)


def verify(data, first=False, git=False):
    revision = FIRST if first else REVISION
    src = data["medium"]["sources"]
    require(set(src) == set(SOURCE) and all(map(hashed, src.values())), "sources")
    for path in STATIC:
        if path != WORKFLOW or not first:
            require(sha(ROOT / path) == src[path], "protocol " + path)
    if git:
        for path, expected in src.items():
            blob = subprocess.check_output(["git", "show", revision + ":" + path], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == expected, "commit " + path)
    for task in TASKS:
        d = data[task]
        require(d["sources"] == src, "mixed sources")
        item(task, d, revision)
    full = data["full"]["reference"]
    require(
        data["file"]["reference"] == dict(full, file=data["file"]["reference"]["file"])
        and data["file"]["prepared"] == data["full"]["prepared"],
        "file and memory",
    )
    require(
        data["large"]["reference"]["parts"] == data["unicode"]["reference"]["parts"],
        "two encodings",
    )
    require(data["super"]["reference"]["endpoints"] == full["endpoints"], "repetition")
    diagnostic = read(HERE / "observed.json")
    require(diagnostic["n"] == N and diagnostic["text_sha256"] == full["text"][-1], "full output")
    return sum(len(row["samples"]) for d in data.values() for row in d["rounds"])


def cross(current, earlier):
    for task in TASKS:
        for k in ("reference", "prepared"):
            require(current[task][k] == earlier[task][k], "revision drift " + task + " " + k)
    now = current["medium"]["sources"]
    old = earlier["medium"]["sources"]
    require(
        {k for k in now if now[k] != old[k]}
        == {
            WORKFLOW,
            "src/rastropy/time/_julian.py",
            "rust/src/time_scale/julian.rs",
        },
        "changes",
    )


def negative(data):
    visit = ("rounds", 1, "samples", "current")
    edits = [
        (("complete",), False),
        (("rounds", 1, "order"), []),
        ((*visit, "observed"), "0" * 64),
        ((*visit, "wall"), False),
        ((*visit, "cpu"), 0),
        ((*visit, "restored"), False),
        ((*visit, "warnings"), ["new"]),
        (("rounds", 0, "samples", "current", "calls"), {}),
        (("host", "cpus"), [0, 1]),
        (("column",), "0" * 64),
        (("reference", "text", 0), "|S23"),
        (("reference", "parts", 1, 4), "0" * 64),
        (("reference", "cache"), []),
    ]
    for path, bad in edits:
        case = deepcopy(data["medium"])
        node = case
        for step in path[:-1]:
            node = node[step]
        node[path[-1]] = bad
        try:
            item("medium", case, REVISION)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true")
    opts = parser.parse_args()
    current, prior = load(), load(True)
    visits = verify(current, git=opts.git) + verify(prior, True, opts.git)
    cross(current, prior)
    print(
        f"Verified {visits} visits and rejected {negative(current)} altered records."
    )
