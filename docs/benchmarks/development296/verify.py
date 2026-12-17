"""Validate complete records, resource counters, traces, inputs and figure data."""

import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from study import (
    ARMS,
    CASES,
    FRAMES,
    HERE,
    ROOT,
    SOURCES,
    STATIC,
    check,
    inputs,
    order,
    require,
    sha,
)

from docs.benchmarks.development275.schedule import ENV

REV = "95d5b221af51bbad8a60aad6aac8add8d373e897"
DETECTOR_REV = "da77d0377999989d29ceccff34d16b3fd3e3f5f3"
CONFIRM_REV = "483d7fa674d4a016cf76729af3b3fb05886eac4e"
DRIVER = "docs/benchmarks/development296/run.py"
OLD_RUN = "44078c6680a71a742a40d784942ea49c88ee7320e383b0ba20f2308c1d41753a"
NEW_RUN = "0930a06885a178afefa962cbcdab02376aa488427fc14456d5db9446f120947b"
KEYS = ("guide", "replica", *CASES[1:])
VERSIONS = {
    "astropy": "7.2.4",
    "matplotlib": "3.11.2",
    "numpy": "2.5.5",
    "photutils": "3.1.1",
    "pillow": "13.0.0",
    "scipy": "1.18.1",
}


def digest(key):
    return isinstance(key, str) and re.fullmatch("[0-9a-f]{64}", key)


def pinned(key):
    file = HERE / (key + ".json")
    require(sha(file) == json.loads((HERE / "pins.json").read_bytes())[key], "digest " + key)
    return json.loads(file.read_bytes())


def compare_output(task, reference):
    if task == "guide":
        for value in reference.values():
            require(
                value["dtype"] == "|u1"
                and digest(value["sha256"])
                and all(type(k) is int and k > 0 for k in value["shape"]),
                "guide field",
            )
        return
    require(digest(reference["png"]) and digest(reference["pixels"]), "image hashes")
    if task == "bitmap":
        require(reference["mode"] == "RGBA" and reference["dimensions"] == [2080, 4128], "bitmap")
        return
    independent = pinned("independent")[task]
    require(
        reference["mode"] == "L"
        and all(reference[k] == independent[k] for k in ("cuts", "pixels", "dimensions")),
        "independent reconstruction",
    )


def verify(task, doc):
    require(doc["task"] == task and doc["inputs"] == inputs(task), "input inventory")
    host = doc["host"]
    runtime = doc["identity"]
    require(
        host["environment"] == ENV
        and host["python"] == "3.12.16"
        and len(host["cpus"]) == 1
        and host["cpus"] == runtime["affinity"]
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and host["model"]
        and host["platform"].startswith("Linux")
        and digest(runtime["binary"])
        and runtime["versions"] == VERSIONS,
        "runtime",
    )
    require(
        set(doc["sources"]) == set(SOURCES) and all(map(digest, doc["sources"].values())),
        "source identities",
    )
    require(set(doc["audit"]) == set(ARMS), "audit arms")
    ref = doc["audit"]["stock"]["output"]
    compare_output(task, ref)
    for arm, entry in doc["audit"].items():
        check(task, arm, entry, ref, True)
    schedule = order(task)
    times = len(schedule) // 4
    require(
        all(Counter(position) == Counter(dict.fromkeys(ARMS, times)) for position in zip(*schedule))
        and Counter(pair for seq in schedule for pair in pairwise(seq))
        == Counter(dict.fromkeys(permutations(ARMS, 2), times)),
        "balance",
    )
    require(len(doc["rounds"]) == 1 + len(schedule), "round count")
    for expected, group in zip([list(ARMS), *schedule], doc["rounds"], strict=True):
        require(group["order"] == expected and set(group["entries"]) == set(ARMS), "order")
        for arm, entry in group["entries"].items():
            check(task, arm, entry, ref, False)


def revision(task):
    return REV if task == "guide" else DETECTOR_REV


def check_sources(task, doc, confirmation=False):
    # The two archived drivers differ only in the JSON representation of
    # detector limit pairs, after the timers and outside the guide branch.
    original = (ROOT / DRIVER).read_bytes().replace(b"[list(pair) for pair in cuts]", b"cuts")
    require(
        sha(ROOT / DRIVER) == NEW_RUN and hashlib.sha256(original).hexdigest() == OLD_RUN,
        "driver history",
    )
    expected = CONFIRM_REV if confirmation else revision(task)
    require(
        doc["host"]["revision"] == expected
        and doc["sources"][DRIVER] == (OLD_RUN if expected == REV else NEW_RUN)
        and all(sha(ROOT / p) == doc["sources"][p] for p in STATIC if p != DRIVER),
        "measured revision or archived sources",
    )


def read(key, folder=None, *, confirmation=False):
    task = "guide" if key == "replica" else key
    if folder is None:
        doc = pinned("hosted_" + key if confirmation else key)
        check_sources(task, doc, confirmation)
    else:
        from study import manifest

        doc = json.loads((folder / task / "result.json").read_bytes())
        if doc["sources"] != manifest():
            confirmed = doc["host"]["revision"] == CONFIRM_REV
            check_sources(task, doc, confirmed)
            source = pinned("hosted_" + key if confirmed else key)
            require(doc["sources"] == source["sources"], "fresh source tree")
    verify(task, doc)
    return doc


def corrupt(task, doc):
    visit = ("rounds", 1, "entries", "previous")
    key = "table_area" if task == "guide" else "pixels"
    tests = [
        (("sources", DRIVER), "invalid digest"),
        (("identity", "affinity"), []),
        (("identity", "versions", "numpy"), "other"),
        (("inputs",), {}),
        (("audit", "current", "calls"), {}),
        (("audit", "previous", "restored"), False),
        (("audit", "stock", "output", key), "0" * 64 if task != "guide" else dict(dtype="bad")),
        (("rounds", 0, "entries", "current", "restored"), False),
        (("rounds", 3, "order"), []),
        ((*visit, "output", key), "unexpected"),
        ((*visit, "warnings"), ["unexpected"]),
        ((*visit, "inner"), -1),
        ((*visit, "wall"), 0),
        ((*visit, "rss"), 0),
        ((*visit, "cpu"), 0),
        ((*visit, "audit"), True),
    ]
    for path, bad in tests:
        changed = deepcopy(doc)
        leaf = changed
        for k in path[:-1]:
            leaf = leaf[k]
        leaf[path[-1]] = bad
        try:
            verify(task, changed)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(tests)


def check_initial(medium):
    initial = pinned("initial")
    require(
        initial["revision"] == REV
        and initial["traceback"][-1] == "ValueError: parity"
        and set(initial["visits"]) == set(ARMS),
        "initial detector attempt",
    )
    for arm, audit in initial["visits"].items():
        require(audit["identity"] == medium["identity"], "original binary")
        check("medium", arm, audit["row"], medium["audit"]["stock"]["output"], True)


def main():
    from report import series

    require(
        len(FRAMES) == len(set(FRAMES.values())) == 24 and all(map(digest, FRAMES.values())),
        "detector manifest",
    )
    jobs = {k: read(k) for k in KEYS}
    confirmed = {k: read(k, confirmation=True) for k in CASES}
    check_initial(jobs["medium"])
    visits, rejected = 0, 0
    for key, doc in jobs.items():
        require(
            doc["sources"] | {DRIVER: OLD_RUN} == jobs["guide"]["sources"],
            "different implementations",
        )
        if key != "guide":
            require(
                doc["identity"] == jobs["medium"]["identity"]
                and doc["host"] | {"revision": DETECTOR_REV} == jobs["medium"]["host"],
                "local host drift",
            )
        rejected += corrupt(doc["task"], doc)
        visits += 4 * (1 + len(doc["rounds"]))
    for key, doc in confirmed.items():
        require(
            doc["sources"] == jobs["medium"]["sources"]
            and doc["identity"] == confirmed["guide"]["identity"]
            and doc["host"] == confirmed["guide"]["host"],
            "confirmation source or host drift",
        )
        require(
            doc["audit"]["stock"]["output"] == jobs[key]["audit"]["stock"]["output"],
            "stock outputs changed between hosts",
        )
        rejected += corrupt(doc["task"], doc)
        visits += 4 * (1 + len(doc["rounds"]))
    data = re.search(
        r'<script id="records" type="application/json">(.+?)</script>',
        (HERE / "results.html").read_text(),
    )
    expected = {"initial": series(jobs), "confirmation": series(confirmed)}
    require(data and json.loads(data[1]) == expected, "chart data")
    print(f"Verified {visits} display runs, {rejected} rejected edits and 24 frame identities")


if __name__ == "__main__":
    main()
