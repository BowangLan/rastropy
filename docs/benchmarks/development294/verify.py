"""Verify FITS operation receipts, controlled pairs and reference states offline."""

import hashlib
import json
import re
from copy import deepcopy

from analysis import HERE, SIZES, summary

ROOT = HERE.parents[2]
REVISION = "8e0974328b3ef0af3f9654c6270431ff143a604f"
RUN = "49945915578"
ORDERS = ["ABCD"] + ["ABDC", "BCAD", "CDBA", "DACB"] * 3


def need(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    def unique(pairs):
        result = dict(pairs)
        need(len(result) == len(pairs), "duplicate key")
        return result

    return json.loads(
        path.read_bytes(), object_pairs_hook=unique, parse_constant=lambda x: need(False, x)
    )


def prior_product(tier):
    # External check against the preceding Kepler study's stock run.
    prior = load(HERE.parent / "development293" / "manifest.json")["stock"][tier]

    def expand(item):
        dtype, n, stride, flags, sha = item
        return ["ndarray", [n], [stride], dtype, flags, sha]

    return dict(
        product=prior["ecsv"],
        series=[expand(a) for a in prior["series"]],
        edges=expand(prior["edges"]),
    )


def validate(doc, tier, manifest):
    k, h = SIZES[tier]
    observed = manifest["local"][tier]["observed"]
    info = doc["info"]
    need(info["run"] == RUN and info["revision"] == REVISION and info["tier"] == tier, "identity")
    need(
        info["versions"] == ["3.12.16", "7.2.4", "2.5.5"] and len(info["affinity"]) == 1, "profile"
    )
    need(info["sources"] == manifest["sources"], "sources")
    need(re.fullmatch("[0-9a-f]{64}", info["binary"]), "binary")
    need(
        len(info["inputs"]) == k + h and info["inputs"] == manifest["local"][tier]["inputs"],
        "inputs",
    )
    high = 0
    for family, nt, nc, nh in [("hess", 5 * h, 26 * h, 6 * h), ("kepler", k, 20 * k, 2 * k)]:
        block = doc["results"][family]
        evidence = block["evidence"]
        cols = [
            ["fits.columns", "python", "numeric record", nt],
            ["fits.columns", "rust", "binary header", nt],
        ]
        fits = cols + [["fits.header", "rust", "card images", nh]]
        need(
            evidence
            == dict(
                tables=nt,
                columns=nc,
                cells=observed[family]["cells"],
                sha256=observed[family]["digest"],
                dispatch=[[], cols, fits],
            ),
            "qualification",
        )
        if family == "hess":
            output = observed[family]["output"]
            calls = [[], [], cols, fits]
            clocks = {"whole"}
        else:
            output = prior_product(tier)
            bb = [["stats.bayesian_blocks", "rust", "measures", 1]]
            calls = [[], [], bb, cols + bb]
            clocks = {"whole", "read"}
        rounds = block["rounds"]
        need(len(rounds) == len(ORDERS), "missing rounds")
        for i, (r, order) in enumerate(zip(rounds, ORDERS, strict=True)):
            need(len(r["samples"]) == 4 and r["warmup"] is (i == 0), "warmup")
            for slot, row in enumerate(r["samples"]):
                need(row["arm"] == order[slot], "order")
                need(row["output"] == output, "reference mismatch")
                need(row["counts"] == (calls[slot] if i == 0 else None), "audit")
                peak = row["peak_kib"]
                need(type(peak) is int and peak >= high and peak > 0, "RSS")
                high = peak
                times = row["timing"]
                need(times.keys() == clocks, "clocks")
                for pair in times.values():
                    need(len(pair) == 2 and all(type(t) is int and t > 0 for t in pair), "sample")
                if "read" in clocks:
                    need(
                        all(times["whole"][j] >= times["read"][j] for j in (0, 1)), "nested clocks"
                    )


def mutations(doc, tier, manifest):
    changes = [
        (("info", "revision"), "1" * 40),
        (("info", "inputs"), {}),
        (("info", "sources"), {}),
        (("info", "affinity"), []),
    ]
    for name in ("hess", "kepler"):
        base = ("results", name)
        cases = [
            (("evidence", "dispatch"), []),
            (("evidence", "cells"), 0),
            (("evidence", "sha256"), "0" * 64),
            (("rounds", 0, "warmup"), False),
            (("rounds", 0, "samples", 3, "counts"), []),
            (("rounds", 2, "samples", 0, "arm"), "A"),
            (("rounds", 5, "samples", 2, "output", "product"), "changed"),
            (("rounds", 11, "samples", 1, "peak_kib"), 0),
            (("rounds", 12, "samples", 3, "timing", "whole", 1), 0),
        ]
        changes.extend((base + keys, value) for keys, value in cases)
    for keys, value in changes:
        altered = deepcopy(doc)
        part = altered
        for key in keys[:-1]:
            part = part[key]
        part[keys[-1]] = value
        try:
            validate(altered, tier, manifest)
        except ValueError:
            continue
        raise AssertionError(f"accepted change {keys}")
    return len(changes)


def main():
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
        "src/rastropy/_fits_image.py": builds / "kepler/_fits_image.py.txt",
    }
    need(frozen.keys() <= manifest["sources"].keys(), "missing historical inputs")
    for name, expected in manifest["sources"].items():
        need(digest(frozen.get(name, ROOT / name)) == expected, name)
    count = 0
    for tier in SIZES:
        path = HERE / f"{tier}.json"
        need(digest(path) == manifest["records"][tier], "record hash")
        doc = load(path)
        validate(doc, tier, manifest)
        count += mutations(doc, tier, manifest)
    data = (HERE / "results.html").read_text().split('id="records">')[1].split("</script>")[0]
    need(json.loads(data) == summary(HERE), "chart data")
    print(f"Verified 312 operations, 6 archive checks and {count} rejected corruptions")


if __name__ == "__main__":
    main()
