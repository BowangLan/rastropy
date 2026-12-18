"""Validate timing boundaries, recorded observations and deliberate corruptions."""

import argparse
import hashlib
import re
import subprocess
from copy import deepcopy

import grid
from overlay import (
    HERE,
    OP,
    ROOT,
    RUNTIME,
    encode,
    files,
    ordered,
    read,
    require,
    schedule,
    sha,
    sources,
)

from docs.benchmarks.development300.audit import baseline

INITIAL = "bae09bd8713e62f8422bd1d69c0b70b7122647ce"
EPOCHS = "255be2f49c45b96a75441e427281258fa66a7502"
COUNTS = {"tutorial": (43, 0), "hhli": (88, 97), "explicit": (185, 0)}
RUNS = {"tutorial": INITIAL, "hhli": INITIAL, "explicit": EPOCHS, "grid": EPOCHS}


def valid_hash(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def positive(x):
    return type(x) is int and x > 0


def validate_source(study, data, git):
    revision = RUNS[study]
    if study == "grid":
        hashes = {k: sha(HERE / k) for k in ("overlay.py", "grid.py", "GRID.md", "grid.sh")}
        require(data["sources"] == hashes, "grid sources")
        recorded = {str((HERE / k).relative_to(ROOT)): v for k, v in hashes.items()}
    else:
        recorded = data["sources"]
        current = sources()
        require(recorded.keys() == current.keys(), "source inventory")
        for path, h in recorded.items():
            require(valid_hash(h), "source hash")
            if path.startswith("docs/"):
                require(current[path] == h, path)
    if git:
        for path, h in recorded.items():
            blob = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == h, path)


def validate(study, data):
    host = data["host"]
    require(data["complete"] is True and host["revision"] == RUNS[study], "revision")
    require(len(host["cpus"]) == 1 and host["environment"] == schedule.ENV, "thread settings")
    require(
        host["schedule"] == sha(schedule.HERE / "schedule.py") and valid_hash(data["native"]),
        "runtime",
    )
    if study == "grid":
        require(data["input"] == grid.INPUT and valid_hash(data["grid"]), "grid data")
        require(data["rounds"].keys() == grid.SHAPES.keys(), "grid cases")
        for size, visits in data["rounds"].items():
            expected = [list(grid.ARMS), *schedule.orders(grid.ARMS, 3)]
            require([v["order"] for v in visits] == expected, "grid order")
            check = visits[0]["samples"]["stock"]
            for i, visit in enumerate(visits):
                require(visit["samples"].keys() == set(grid.ARMS), "grid arms")
                for arm, row in visit["samples"].items():
                    require(
                        row["binary"] == (data["native"] if arm == "current" else None),
                        "grid binary",
                    )
                    require(row["calls"] == grid.dispatch(size, arm, i == 0), "grid route")
                    for field in ("inputs", "output"):
                        require(
                            valid_hash(row[field]) and row[field] == check[field], "grid parity"
                        )
                    require(all(positive(row[k]) for k in ("wall", "cpu", "peak")), "clock")
        return
    task = "hhli" if study == "explicit" else study
    require(data["task"] == task and data["inputs"] == files(task), "input")
    require(valid_hash(data["wheel"]), "wheel")
    baseline(task, "guide", data["baseline"])
    value = hashlib.sha256(encode(data["baseline"])).hexdigest()
    visits = data["rounds"]
    require([v["order"] for v in visits] == ordered(task), "order")
    for i, visit in enumerate(visits):
        require(visit["index"] == i and set(visit["order"]) == visit["samples"].keys(), "arms")
        for arm, row in visit["samples"].items():
            require(row["arm"] == arm and row["trace"] == (i == 0), "phase")
            require(row["versions"] == RUNTIME and row["cpu"] == host["cpus"], "runtime")
            require(row["restored"] and row["digest"] == value, "science and bindings")
            active = arm in ("previous", "current")
            require(row["binary"] == (data["native"] if active else None), "binary")
            t = row["ns"]
            require(
                set(t) == {"total", "hi", "map", "render_exit"} and all(map(positive, t.values())),
                "times",
            )
            require(
                t["total"] == t["hi"] + t["map"] + t["render_exit"] and positive(row["peak"]),
                "elapsed",
            )
            calls = row["dispatch"]
            if active and not i:
                require(all(positive(c[3]) for c in calls), "dispatch counts")
                take = [c for c in calls if c[0] == OP]
                target, refs = COUNTS[study]
                expected = [[OP, "astropy", "first", 2]]
                if refs:
                    expected.append([OP, "astropy", "reference", refs])
                expected.append([OP, "rust", "rotation", target])
                require(take == (expected if arm == "current" else []), "overlay dispatch")
                for order in ("0", "1"):
                    require(["spectral_cube.moment_cubewise", "rust", order, 1] in calls, "moments")
            else:
                require(not calls, "unexpected dispatch")


def corrupt(study, data):
    is_grid = study == "grid"
    prefix = ("rounds", "medium") if is_grid else ("rounds",)
    current = (*prefix, 1, "samples", "current")
    failures = [
        (("complete",), False),
        (("host", "cpus"), []),
        ((*prefix, 0, "order"), []),
        ((*current, "binary"), None),
        ((*current, "peak"), 0),
        ((*prefix, 0, "samples", "current", "calls" if is_grid else "dispatch"), {}),
    ]
    if is_grid:
        failures.extend(
            [
                ((*current, k), v)
                for k, v in (("inputs", "1" * 64), ("output", "0" * 64), ("cpu", 0), ("wall", 0))
            ]
        )
    else:
        failures.extend(
            [
                ((*current, "ns", "hi"), 1),
                ((*current, "digest"), "0" * 64),
                ((*current, "restored"), False),
                (("baseline", "plots", 0, "c_order"), "0" * 64),
                (("baseline", "warnings"), []),
            ]
        )
    for path, value in failures:
        bad = deepcopy(data)
        obj = bad
        for k in path[:-1]:
            obj = obj[k]
        obj[path[-1]] = value
        try:
            validate(study, bad)
        except (AssertionError, ValueError):
            continue
        raise AssertionError(path)
    return len(failures)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read(HERE / "pins.json")
    require(set(pins) == {f"{k}.json" for k in (*RUNS, "stock", "scoped", "qualify")}, "archives")
    for file, h in pins.items():
        require(sha(HERE / file) == h, file)
    stock = read(HERE / "stock.json")
    scoped = read(HERE / "scoped.json")
    require(
        stock.pop("calls") == {}
        and scoped.pop("calls")
        == {
            OP + "|astropy|first": 2,
            OP + "|rust|rotation": 199,
            OP + "|astropy|reference": 2,
        },
        "upstream routes",
    )
    require(stock == scoped and len(stock["warnings"]) == 91, "upstream outcomes")
    reports = [x[-1] for x in stock["outcomes"]]
    require(
        reports.count("passed") == 252 and reports.count("skipped") == 5 and len(reports) == 257,
        "tests",
    )
    require(
        read(HERE / "qualify.json") == dict(pairs=4539900, rust=810, trials=840), "differential"
    )
    rejected = 0
    for key in RUNS:
        data = read(HERE / f"{key}.json")
        validate_source(key, data, args.git)
        validate(key, data)
        rejected += corrupt(key, data)
    print(f"Verified 140 tutorial visits and 260 grid visits. Rejected {rejected} changed records.")


if __name__ == "__main__":
    main()
