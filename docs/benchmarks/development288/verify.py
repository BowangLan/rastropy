"""Validate the published records separately from the statistical analysis."""

import hashlib
import json
import re
from copy import deepcopy

from run import ARMS, BLOCKS, CASES, HERE, PRIOR, SOURCES, canonical, route

from benchmarks.fermi_flags import FLAGS, SELECTED, SIZES
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

BUILD = "f6fe18989bb9341e03ca7360e36fb4ee7ca2fa00"
PINS = {
    "medium": "8f601d5660755235bc89f579761f9c0118140305ca40685b15309b3106cee35d",
    "large": "e7f7ee4d15cc6414e14d0a18154e42c9b6ca3b7230676880cd226dc6865f94f8",
    "super": "31805c004a2646ab01237f80d6e7945ad6f93642860a8e563af431ff884e554f",
}
LOCAL = {
    "objgraph-stock": "e5669e21d893f9aba38041a9f55cb6052d28a5b73ad378ad9814b1fdcc3736e5",
    "objgraph-scoped": "5d0d7787317f30656067473e5d523018d6c1d280a608a1b84bb78b84acb8ac27",
    "stock": "04d8637aa63c955b34d9494eae05aa2db345802ae267cca339815215d8614ca4",
    "scoped": "57d358d1e28805bbe0cdbc6c10e3772485299cd1992292d27a70c14020157348",
    "limits": "3906d24e285c716ea196f901d19d2515eafe82bad3fce0638c731a14815466cc",
    "reference": "f473149d9f1d67ff9cf5db4707d491664bc29ac5332aba3a35cb33d6b63bb0aa",
}
FILES = {
    "medium": "aa76ee2e3dbbb1adf0258ef071777bb036a01eea77e5f3138b4cb99ab9b5e966",
    "large": "2b1857f40b91b0c5e830871a5e97a9f41c8aba458b7ea89419577777c4633398",
    "super": "11f806211b774749bcd5986007cc481a29f369ff1457865645c5b22f7c5f6f6b",
}


def valid(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}", v)


def load_local(key):
    file = HERE / f"{key}.json"
    require(sha(file) == LOCAL[key], "local digest")
    return json.loads(file.read_bytes())


def evidence(doc, tier):
    reference = load_local("reference")[tier]
    require(doc["input"] == reference["input"] and doc["truth"] == reference["truth"], "raw inputs")
    require(set(doc["gate"]) == set(CASES), "cases")
    tokens = {}
    for case, state in doc["gate"].items():
        table = case == "table"
        expected = reference["truth"]["full" if table else "subset"]
        n = (SIZES if table else SELECTED)[tier]
        cols = state["columns"]
        require(
            state["warnings"] == [] and len(cols) == (23 if table else 6), "warnings or columns"
        )
        if table:
            require(
                set(state["names"]) == set(cols)
                and len(state["names"]) == 23
                and valid(state["meta"]),
                "metadata",
            )
            require(cols["ENERGY"]["unit"] == "MeV", "energy units")
        else:
            require(
                state["file"] == FILES[tier]
                and state["size"] == 5760 + ((n * 28 + 2879) // 2880) * 2880,
                "export bytes",
            )
        for key, column in cols.items():
            require(column["shape"][0] == n and valid(column["sha256"]), "column storage")
            if key in FLAGS:
                require(
                    column["shape"] == [n, 32]
                    and column["strides"] == [32, 1]
                    and column["dtype"] == "|b1"
                    and column["kind"] == ("Column" if table else "ndarray"),
                    "bit layout",
                )
        require(all(cols[k]["sha256"] == v for k, v in expected.items()), "column values")
        tokens[case] = hashlib.sha256(canonical(state)).hexdigest()

    require([r["order"] for r in doc["samples"]] == orders(ARMS, BLOCKS[tier]), "order")
    peaks = dict.fromkeys(ARMS, 0)
    calls = 0
    for visit in [doc["warmup"], *(v["arms"] for v in doc["samples"])]:
        require(set(visit) == set(ARMS), "arms")
        for arm, cases in visit.items():
            require(set(cases) == set(CASES), "case set")
            for case in CASES:
                trial = cases[case]
                require(trial["sha256"] == tokens[case], "changed observation")
                require(trial["route"] == route(tier, arm, case), "dispatch")
                require(
                    all(type(trial[k]) is int and trial[k] > 0 for k in ("wall", "cpu", "rss")),
                    "clock",
                )
                split = trial["select"]
                require(
                    (split is None)
                    if case == "table"
                    else type(split) is int and 0 < split < trial["wall"],
                    "split",
                )
                require(trial["rss"] >= peaks[arm], "peak memory")
                peaks[arm] = trial["rss"]
                calls += 1
    return calls


def validate(path, tier, archive=True):
    raw = path.read_bytes()
    doc = json.loads(raw)
    require(raw == canonical(doc) and doc["tier"] == tier and doc["previous"] == PRIOR, "record")
    host = doc["host"]
    require(host["revision"] != PRIOR, "current and previous revisions must differ")
    if archive:
        require(sha(path) == PINS[tier] and host["revision"] == BUILD, "publication")
    require(
        re.fullmatch("[0-9a-f]{40}", host["revision"]) and host["python"] == "3.12.16", "version"
    )
    require(
        host["environment"] == ENV
        and len(host["cpus"]) == 1
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "worker environment",
    )
    require(
        set(doc["sources"]) == set(SOURCES) and all(valid(doc["sources"][s]) for s in SOURCES),
        "source set",
    )
    for name in SOURCES:
        if not archive or name.startswith(("benchmarks/", "docs/", "examples/")):
            require(doc["sources"][name] == sha(ROOT / name), name)
    procs = doc["processes"]
    require(set(procs) == set(ARMS), "interpreters")
    for arm, p in procs.items():
        require(
            p["astropy"] == "7.2.4" and p["numpy"] == "2.5.5" and p["input"] == doc["input"],
            "dependencies",
        )
        require(
            p["column"] == "6358b03428a0857d8bd9a0e502657c46bde97fe88684652e3bbcf69908c58c68"
            and p["record"] == "5cdfc3fc9711ac8450a42179ba9038ee80d4b906ccb76dc2e1947191cdfaf5ee",
            "FITS modules",
        )
        require(p["binary"] is None if arm in ("stock", "control") else valid(p["binary"]), "build")
    require(procs["previous"]["binary"] != procs["current"]["binary"], "identical wheels")
    evidence(doc, tier)
    return doc


def corrupt(doc, tier):
    p = ("samples", 0, "arms", "current", "product")
    for key, bad in [
        (("samples", 1, "order"), []),
        (("warmup", "control", "table", "wall"), 0),
        (("gate", "table", "columns", "EVENT_TYPE", "sha256"), "f" * 64),
        (("gate", "product", "file"), "e" * 64),
        (("truth", "full", "EVENT_ID"), "d" * 64),
        ((*p, "route"), {}),
        ((*p, "sha256"), "b" * 64),
        ((*p, "select"), 0),
    ]:
        copy = deepcopy(doc)
        item = copy
        for name in key[:-1]:
            item = item[name]
        item[key[-1]] = bad
        try:
            evidence(copy, tier)
        except ValueError:
            continue
        raise AssertionError(key)


def installed(prefix, passed, skipped, unpacks):
    a, b = load_local(prefix + "stock"), load_local(prefix + "scoped")
    require(
        not a.pop("dispatch")
        and b.pop("dispatch")
        == [
            ["fits.pack_bits", "astropy", "reference", 15],
            ["fits.pack_bits", "rust", "binary table X", 9],
            ["fits.unpack_bits", "astropy", "reference", 9],
            ["fits.unpack_bits", "rust", "binary table X", unpacks],
        ],
        "installed FITS dispatch",
    )
    require(
        a == b
        and a["status"] == 0
        and a["counts"] == dict(passed=passed, skipped=skipped)
        and len(a["warnings"]) == 4,
        "installed FITS tests",
    )


def ancillary():
    installed("", 542, 11, 10)
    installed("objgraph-", 545, 8, 12)
    limits = load_local("limits")
    require(
        [(v["rows"], v["width"], v["accelerated"]) for v in limits]
        == [(2**24, 15, True), (2**24, 16, True), (2**24, 17, False), (2**24 + 1, 8, False)],
        "limits",
    )
    for case in limits:
        require(
            case["input"] != case["output"]
            and all(valid(case[k]) for k in ("input", "logical", "output")),
            "boundary bytes",
        )


def main():
    from report import load, series

    ancillary()
    docs = load(None)
    count = 0
    for tier, d in docs.items():
        require(d["sources"] == docs["medium"]["sources"], "different sources")
        count += evidence(d, tier)
        corrupt(d, tier)
    require(count == 312, "call count")
    chart = (HERE / "results.html").read_text()
    data = re.search(r'<script id="records" type="application/json">(.+?)</script>', chart)
    require(data and json.loads(data[1]) == series(docs), "plot data")
    print("Verified 312 Fermi operations, 24 rejected changes, 4 limits and installed tests")


if __name__ == "__main__":
    main()
