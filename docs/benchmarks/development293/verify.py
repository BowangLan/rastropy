"""Verify the published Kepler records offline, including every timed pairing."""

import hashlib
import json
import re
from copy import deepcopy

from analysis import CLOCKS, HERE, SCOPES, TIERS, summary

ROOT = HERE.parents[2]
REVISION = "d62c430ec914e70f6f56412c11d8b04f63e70b73"
RUN = "49935347348"
ORDERS = ["ABC"] + ["ABC", "BCA", "CAB", "CBA", "ACB", "BAC"] * 2
COUNTS = {"medium": (2, 5123, 36), "large": (5, 16554, 90), "super": (17, 58938, 328)}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def load(path):
    def unique(items):
        result = dict(items)
        need(len(items) == len(result), "duplicate JSON key")
        return result

    return json.loads(
        path.read_bytes(), object_pairs_hook=unique, parse_constant=lambda k: need(False, k)
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(data, tier, manifest):
    q, n, edges = COUNTS[tier]
    need(data["tier"] == tier, "tier")
    info = data["info"]
    need(info["revision"] == REVISION and info["run"] == RUN and info["job"] == "blocks", "run")
    need(info["packages"] == {"astropy": "7.2.4", "numpy": "2.5.5"}, "stack")
    need(info["python"] == "3.12.16" and len(info["affinity"]) == 1, "profile")
    need(re.fullmatch("[0-9a-f]{64}", info["native"]), "native identity")
    need(info["sources"] == manifest["sources"], "source revision")
    need(info["dispatch"] == [["stats.bayesian_blocks", "rust", "measures", 1]], "dispatch")
    files = load(HERE.parent / "development215/notebook/data.json")
    inputs = {k.split("/")[-1]: v for k, v in sorted(files.items()) if k.endswith(".fits")}
    need(len(inputs) == 17 and info["inputs"] == dict(list(inputs.items())[:q]), "input selection")
    reference = manifest["stock"][tier]
    need(reference["edges"][:4] == ["<f8", edges, 8, 1287], "reference edges")
    need(len(reference["series"]) == 3, "series")
    for array in reference["series"]:
        need(array[:4] == ["<f8", n, 8, 1283], "reference input")
    rows = data["rows"]
    need(len(rows) == 39, "missing rows")
    peak = 0
    for i, row in enumerate(rows):
        run, slot = divmod(i, 3)
        need(row["round"] == run and row["warmup"] is (run == 0), "warmup")
        need(row["role"] == ORDERS[run][slot], "arm order")
        need(row["result"] == reference, "series, edges or output")
        need(
            type(row["peak_kib"]) is int and row["peak_kib"] >= peak and row["peak_kib"] > 0, "RSS"
        )
        peak = row["peak_kib"]
        for scope in SCOPES:
            need(
                len(row[scope]) == 2 and all(type(t) is int and t > 0 for t in row[scope]), "clock"
            )
        need(all(row["whole"][k] >= row["fit"][k] for k in (0, 1)), "nested clocks")


def corruptions(data, tier, manifest):
    cases = [
        ("info", "run", "0"),
        ("info", "inputs", {}),
        ("info", "dispatch", []),
        ("info", "sources", {}),
        ("info", "affinity", [0, 1]),
        (0, "warmup", False),
        (1, "role", "A"),
        (38, "round", 10),
        (21, "fit", [0, 1]),
        (22, "whole", [1, 1]),
        (30, "peak_kib", 0),
        (38, "result", {}),
    ]
    for index, field, value in cases:
        copy = deepcopy(data)
        part = copy["info"] if index == "info" else copy["rows"][index]
        part[field] = value
        try:
            validate(copy, tier, manifest)
        except ValueError:
            continue
        raise AssertionError(f"accepted invalid {field}")
    return len(cases)


def verify():
    manifest = load(HERE / "manifest.json")
    # Validate every measured file, including the pre-short-series solver
    # and registration, even in a shallow checkout without the old tree.
    builds = HERE.parent / "builds"
    frozen = {
        "Cargo.lock": builds / "5efe330/Cargo.lock.txt",
        "uv.lock": builds / "5efe330/uv.lock.txt",
        "src/rastropy/_config.py": builds / "5efe330/_config.py.txt",
        "rust/src/lib.rs": builds / f"kepler/lib-{REVISION[:8]}.rs.txt",
        "rust/src/measure_blocks.rs": builds / "kepler/measure_blocks.rs.txt",
        "src/rastropy/stats/_events.py": builds / "kepler/_events.py.txt",
    }
    need(frozen.keys() <= manifest["sources"].keys(), "missing historical inputs")
    for name, expected in manifest["sources"].items():
        need(digest(frozen.get(name, ROOT / name)) == expected, name)
    checks = 0
    for tier in TIERS:
        path = HERE / f"{tier}.json"
        need(digest(path) == manifest["records"][tier], "published SHA-256")
        data = load(path)
        validate(data, tier, manifest)
        checks += corruptions(data, tier, manifest)
    summary_data = summary(HERE)
    chart = (HERE / "results.html").read_text().split('id="records">')[1].split("</script>")[0]
    need(json.loads(chart) == summary_data, "chart data")
    print(
        f"Verified 117 operations, {checks} rejected corruptions, "
        f"{len(TIERS) * len(SCOPES) * len(CLOCKS)} comparisons"
    )


if __name__ == "__main__":
    verify()
