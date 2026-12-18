"""Revalidate the two FITS studies, including the original offline notebook audit."""

import argparse
import hashlib
import json
import subprocess
import sys
from copy import deepcopy

from study import ARMS, CASES, HERE, ROOT, manifest, orders, require, sha, transit

from docs.benchmarks.development275 import schedule
from docs.benchmarks.development340 import run as palomar

sys.path.insert(0, str(HERE.parent / "development278"))
import report as transit_checks  # noqa: E402

REVISION = "a1902145f7c2a3d7d568150ae40b428b8ebf2be7"
JOB = "50328852437"
EXPORT = "da69ae2885befcf760ec776df75982a0cc0db72a"
EXPORT_JOB = "50330271371"
CARD = "fits.Card.__getitem__|rust|scalar fields"
CACHED = "fits.Card.__getitem__|python|cached fields"
COPY = "fits.Header.copy|rust|shallow cards"
TYPES = ("medium", "large", "super")
SIZES = dict(zip(CASES, (1639, 31446, 69302, 546856, 4527), strict=True))
WARNINGS = dict(zip(CASES, (9, 72, 153, 21, 0), strict=True))
READS = dict(zip(CASES, (94, 808, 1715, 104, 3483), strict=True))
HITS = dict(zip(CASES, (456, 3816, 8103, 312, 13407), strict=True))
hex_digest = transit_checks.hex_digest
positive = transit_checks.positive


def read(name):
    folder = palomar.HERE if name in TYPES else HERE
    return json.loads((folder / f"{name}.json").read_bytes())


def files(data, history):
    for tasks, here, revision, expected in (
        (("tables", "kepler"), HERE, REVISION, manifest()),
        (TYPES, palomar.HERE, EXPORT, palomar.sources()),
    ):
        pins = json.loads((here / "digests.json").read_bytes())
        require(pins.keys() == {k + ".json" for k in tasks}, "file set")
        sources = data[tasks[0]]["sources"]
        for k in tasks:
            require(sha(here / f"{k}.json") == pins[f"{k}.json"], k + " checksum")
            require(data[k]["sources"] == sources, k + " sources")
        require(sources.keys() == expected.keys(), "manifest")
        for key, digest in sources.items():
            require(hex_digest(digest), "digest")
            if key.startswith(("docs/", "benchmarks/", ".github/")):
                require(digest == expected[key], key)
            if history:
                raw = subprocess.check_output(["git", "show", f"{revision}:{key}"], cwd=ROOT)
                require(hashlib.sha256(raw).hexdigest() == digest, "history " + key)


def common(data, key):
    export = key in TYPES
    info = data["host"]
    expected_job = {"tables": None, "kepler": JOB}.get(key, EXPORT_JOB)
    require(
        data["job"] == expected_job and info["revision"] == (EXPORT if export else REVISION),
        "job",
    )
    cpu = info["cpus"]
    require(
        len(cpu) == 1
        and type(cpu[0]) is int
        and cpu[0] >= 0
        and info["model"]
        and info["platform"],
        "host",
    )
    require(
        info["environment"] == schedule.ENV and info["python"] == transit_checks.VERSIONS[0],
        "runtime",
    )
    require(info["schedule"] == sha(HERE.parent / "development275/schedule.py"), "protocol")
    require(hex_digest(data["wheel"]), "wheel")
    native = data["native"]
    if export:
        require(data["tier"] == key and hex_digest(native), "tier")
    else:
        require(data["task"] == key and data["complete"] is True, "task")
        require(
            set(native) == set(transit.ENGINES)
            and hex_digest(native["current"])
            and len(set(native.values())) == 1,
            "binary",
        )


def calls(name, arm):
    if arm not in transit.ENGINES:
        return {}
    result = {}
    if arm == "current":
        result.update({CARD: READS[name], CACHED: HITS[name]})
    if name == "metadata":
        return result
    n = {"quarter": 1, "eight": 8, "seventeen": 17, "sdss": 1}[name]
    result["fits.header|rust|card images"] = 2 * n
    result["units.parse|astropy|reference"] = WARNINGS[name]
    if name == "sdss":
        result["units.suggest|rust|character bound"] = 1
    else:
        result["fits.columns|rust|binary header"] = n
        result["fits.columns|python|numeric record"] = n
        result["units.suggest|rust|character bound"] = 3
        result["units.suggest|rust|same registry"] = 9 * n - 3
    return result


def notebook(record):
    # The earliest archive had a different stock digest on another host.
    # The most recent unit-parsing replay provides a matching observation.
    transit_checks.check_notebook(record, transit_checks.read(transit_checks.PRIOR))
    units = transit_checks.read(HERE.parent / "development299/kepler.json")
    stock = units["rounds"][0]["samples"]["stock"]["observation"]
    require(record["rounds"][0]["samples"]["stock"]["observation"] == stock, "Kepler replay")
    for i, group in enumerate(record["rounds"]):
        require(set(group["dispatch"]) == set(transit.ENGINES), "notebook dispatch")
        for arm in transit.ENGINES:
            route = calls("seventeen", arm)
            if arm == "previous":
                route = {k: v for k, v in route.items() if k.startswith("units.")}
            else:
                route["fits.header|rust|card images"] = 68
                route["fits.columns|rust|binary header"] = 34
            route["units.parse|rust|generic"] = 108
            require(
                group["dispatch"][arm] == dict(restored=True, counts=route if not i else {}),
                "notebook calls",
            )


def export_calls(task, arm, n):
    route = {}
    if task == "pipeline" and arm in transit.ENGINES:
        route = {
            "fits.header|rust|card images": 2 * n,
            "fits.scale|rust|pseudo integer": 2 * n,
            "fits.datasum|rust|image": 3 * n,
            "fits.checksum|rust|storage bytes": 5 * n,
            "fits.write|rust|pseudo integer": n,
        }
    if arm == "current":
        route[COPY] = n * palomar.batch(n, task) * (1 if task == "copy" else 2)
    return route


def validate(data, key):
    common(data, key)
    if key == "kepler":
        return notebook(data)
    export = key in TYPES
    schedule_expected = [list(ARMS), *schedule.orders(ARMS, 3)] if export else orders()
    groups = data["rounds"]
    require(len(groups) == len(schedule_expected), "round count")
    seen = set()
    if export:
        n = len(palomar.lfc.TIERS[key])
        reference = groups[0][0]
    else:
        reference = groups[0]["samples"]["stock"]
    for i, (g, order) in enumerate(zip(groups, schedule_expected, strict=True)):
        if export:
            visits = g
            require([v["arm"] for v in visits] == order, "CCD order")
        else:
            require(
                g["index"] == i and g["order"] == order and set(g["samples"]) == set(order),
                "table order",
            )
            visits = [g["samples"][arm] for arm in order]
        for arm, v in zip(order, visits, strict=True):
            expected = data["native"] if export else data["native"].get(arm)
            require(v["native"] == (expected if arm in transit.ENGINES else None), "worker build")
            require(
                v["arm"] == arm
                and v["versions"] == transit_checks.VERSIONS[1:]
                and positive(v["rss"]),
                "worker",
            )
            require(v["cpu" if export else "cpus"] == data["host"]["cpus"], "CPU affinity")
            if export:
                require(
                    v["source"] == reference["source"]
                    and hex_digest(v["source"])
                    and v["restored"] is True,
                    "frame state",
                )
            else:
                require(v["gate"] is (i == 0), "gate")
            field = "tasks" if export else "rows"
            require(set(v[field]) == set(palomar.TASKS if export else CASES), "tasks")
            clocks = []
            for name, r in v[field].items():
                ref = reference[field][name]
                hashkey = "observed" if export else "sha256"
                require(hex_digest(r[hashkey]) and r[hashkey] == ref[hashkey], "output")
                require(positive(r["wall"]) and positive(r["cpu"]), "clock")
                clocks.append((r["wall"], r["cpu"]))
                if export:
                    require(r["count"] == palomar.batch(n, name), "batch size")
                    msgs = r["warnings"]
                    require(
                        msgs == ref["warnings"] and len(msgs) == (n if name == "pipeline" else 0),
                        "WCS warnings",
                    )
                    require(
                        all(w[0] == "FITSFixedWarning" and "MJD-OBS" in w[1] for w in msgs),
                        "warning category",
                    )
                    route = export_calls(name, arm, n)
                else:
                    require(
                        r["size"] == SIZES[name]
                        and r["warnings"] == WARNINGS[name]
                        and r["restored"] is True,
                        "table state",
                    )
                    route = calls(name, arm)
                require(r["calls"] == (route if not i else {}), "dispatch " + name)
            stamp = tuple(sorted(clocks))
            require(stamp not in seen, "duplicate timings")
            seen.add(stamp)


def reject(doc, key):
    changes = [(("host", "revision"), "0" * 40), (("rounds",), []), (("job",), "unknown")]
    if key in TYPES:
        path = ("rounds", 0, 3, "tasks")
        changes += [
            (path + ("copy", "calls", COPY), 0),
            (path + ("hdu", "count"), 0),
            (path + ("pipeline", "warnings"), []),
            (path + ("pipeline", "observed"), "a" * 64),
            (path + ("hdu", "cpu"), 0),
        ]
    else:
        path = ("rounds", 0, "samples", "current")
        if key == "kepler":
            changes += [
                (("rounds", 0, "dispatch", "current", "counts", CARD), 0),
                (path + ("observation",), "a" * 64),
                (path + ("elapsed_ns",), 0),
                (path + ("cell_wall_ns", "cell-08"), -1),
            ]
        else:
            changes += [
                (path + ("rows", "metadata", "calls", CARD), 0),
                (path + ("rows", "sdss", "sha256"), "b" * 64),
                (path + ("rows", "quarter", "warnings"), 0),
                (path + ("rows", "seventeen", "wall"), -1),
            ]
    for steps, value in changes:
        bad = deepcopy(doc)
        obj = bad
        for k in steps[:-1]:
            obj = obj[k]
        obj[steps[-1]] = value
        try:
            validate(bad, key)
        except ValueError:
            continue
        raise ValueError(f"Accepted altered {key} {steps}")
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    data = {k: read(k) for k in ("kepler", "tables", *TYPES)}
    files(data, args.git)
    total = 0
    for k, doc in data.items():
        validate(doc, k)
        total += reject(doc, k)
        print(k, len(doc["rounds"]) * 4, "visits")
    print("Rejected", total, "altered measurements")


if __name__ == "__main__":
    main()
