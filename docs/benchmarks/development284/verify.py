"""Offline audit of the captured measurements and their interpretation."""

import json
import re
from copy import deepcopy
from itertools import product

from analysis import overhead, read, series
from run import ARMS, BLOCKS, HERE, PRIOR, SOURCES, batches, canonical, digest

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

REV = "65283cc0daafabc32ed68ffe81e531d0a5d7d6d3"
PROBE = "3a8bb7af37dd28bec0936f5b714c535dceca360a"
PUBLIC = {
    "guide": "3c40ddb04d9dde5ab7edd9a5ac31f33867f81d2671ba48c20a873737228268dd",
    "medium": "34f3e844d3b80e3c7c7548fa023e00b5a7ea8d9a6504a7e0e3114c8d823a97ea",
    "large": "d00b55a5027ae2e7a4cfd0ab8770009f6a9e37a0a98d3adad2aad0e0b8abe28a",
    "super": "50283d7ff7c44cf140d23adce3970e222c7495b1f1b3874192fa2911298da06e",
    "reference": "c23585279b7e8dbf86901f6dad6b34db86468b5340c7d031e23b46f65922dfd4",
}
LOCAL = {
    "local": "3a44636ea8362d23310f6b8f20743b7b0b2021d9761146a7eee0c0d2682bdccb",
    "stock": "592a9a39e873be071d79ae67d1e52276ba72909ffcfd2e551b38185d8adc2861",
    "scoped": "e50fca100efd21a3058d81fc536195136a096bcc4222d212b1430ae4fa064bf9",
    "overhead": "b613d59d7bf37395b04616454a3a85fc39f5ddbdfc3901086a82a780870b1771",
}
VERSIONS = dict(
    astropy="7.2.4", numpy="2.5.5", ccdproc="2.5.1", scipy="1.18.1", astroscrappy="1.3.0"
)


def valid(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def host(info, revision):
    require(info["revision"] == revision and info["python"] == "3.12.16", "revision")
    require(len(info["cpus"]) == 1 and info["environment"] == ENV, "isolation")
    require(info["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule")


def calls(tier, doc):
    schedule = orders(ARMS, BLOCKS[tier])
    require([r["order"] for r in doc["samples"]] == schedule, "order")
    expected = batches(tier)
    require(doc["gate"].keys() == expected.keys(), "cases")
    tokens = {}
    for case, evidence in doc["gate"].items():
        keys = evidence["arrays"]
        n = 62 if tier == "guide" else 8 if case == "reduction" else 3
        require(len(keys) == n and all(map(valid, keys.values())), "captured arrays")
        require("state" in keys and evidence["warnings"] == [], "state or warnings")
        tokens[case] = digest(canonical(evidence))
    peaks = {arm: 0 for arm in ARMS}
    count = 0
    for visit in [doc["warmup"], *(row["arms"] for row in doc["samples"])]:
        require(set(visit) == set(ARMS), "arm coverage")
        for arm, cases in visit.items():
            require(expected.keys() == cases.keys(), "incomplete visit")
            for case, n in expected.items():
                samples = cases[case]
                require(len(samples) == n, "batch size")
                route = None
                if arm in ("previous", "current"):
                    route = [int(case == "reduction")]
                    if arm == "current":
                        route += [5, 3] if tier == "guide" else [1, 0]
                for s in samples:
                    require(s["route"] == route, "dispatch")
                    require(s["output"] == tokens[case], "observed output")
                    for key in ("wall", "cpu", "rss_kib"):
                        require(type(s[key]) is int and s[key] > 0, "timing or memory")
                    require(s["rss_kib"] >= peaks[arm], "peak decreased")
                    peaks[arm] = s["rss_kib"]
                    count += 1
    return count


def verify_tier(tier, doc, prior):
    require(doc["tier"] == tier and doc["previous"] == PRIOR, "baseline")
    host(doc["host"], REV)
    sources = doc["sources"]
    require(set(sources) == set(SOURCES) and all(map(valid, sources.values())), "sources")
    for key in SOURCES:
        if key.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / key) == sources[key], key)
    processes = doc["processes"]
    require(set(processes) == set(ARMS), "processes")
    for arm, row in processes.items():
        require(row["versions"] == VERSIONS, "installation")
        require(row["source"] == (c.MANUAL if tier == "guide" else c.LFC), "input file")
        require(row["input"] == processes["stock"]["input"] and valid(row["input"]), "input")
        if arm in ("stock", "control"):
            require(row["binary"] is None, "stock process")
        else:
            require(valid(row["binary"]), "missing binary")
    require(processes["previous"]["binary"] != processes["current"]["binary"], "builds")
    arrays = doc["gate"]["reduction"]["arrays"]
    if tier == "guide":
        require(processes["stock"]["input"] == c.BLOCKS, "guide")
        require(arrays.keys() == prior.keys(), "completeness")
    else:
        require(arrays == prior, "prior Palomar observations")
    return calls(tier, doc)


def references(past, timed):
    local = read("local")
    ref = read("reference")["reference"]
    host(ref["host"], PROBE)
    require(ref["driver"] == local["driver"] == sha(HERE / "reference.py"), "reference driver")
    require(local["records"]["000"]["arrays"] == past, "historical replay")
    rows = ref["records"]
    require(set(rows) == {"".join(bits) for bits in product("01", repeat=3)}, "factorial")
    changed = {k for k in timed if timed[k] != past[k]}
    data = {k for k in changed if k.endswith(".data")}
    sigma = {k for k in changed if k.endswith(".sigma")}
    require(len(changed) == 10 and len(data) == 7 and len(sigma) == 3, "CPU variation")
    for tag, row in rows.items():
        info = row["info"]
        for bit, key in zip(tag[:2], ("numpy", "scipy"), strict=True):
            require(info[key]["core"] == ("Haswell" if bit == "1" else "SkylakeX"), "core")
            same = local["records"]["000"]["info"][key]
            require(same["library"] == info[key]["library"], "BLAS binary")
        features = ["X86_V3"] if tag[2] == "1" else ["X86_V3", "X86_V4", "AVX512_ICL"]
        require(info["features"] == features, "NumPy dispatch")
        delta = (data if tag[0] == "1" else set()) | (sigma if tag[2] == "1" else set())
        require(row["delta"].keys() == delta, "changed pixels")
        require(
            row["arrays"] == {k: past[k] if k in delta else v for k, v in timed.items()},
            "unexplained stock change",
        )
        for item in row["delta"].values():
            require(item["pixels"] > 0 and 0 < item["max_absolute"] < 4.45e-15, "delta size")


def diagnostic(gain):
    doc = read("overhead")
    host(doc["host"], PROBE)
    require(doc["source"] == c.LFC and doc["arrays"] == gain, "gain output")
    require(doc["driver"] == sha(HERE / "overhead.py") and valid(doc["binary"]), "driver")
    arms = ("stock", "control", "uncertainties", "both")
    require([r["order"] for r in doc["rounds"]] == orders(arms, 8), "local order")
    for row in [doc["warmup"], *(r["arms"] for r in doc["rounds"])]:
        require(set(row) == set(arms), "local arm")
        for mode, values in row.items():
            n = 0 if mode in arms[:2] else 8
            require(len(values["empty"]) == n and len(values["gain"]) == 8, "local batch")
            require(all(type(t) is int and t > 0 for t in values["gain"] + values["empty"]), "time")
    require(overhead()[1][-1]["decision"] == "Unstable", "local control")


def upstream():
    stock, scoped = read("stock"), read("scoped")
    require(scoped.pop("dispatch") == dict(median=4, errors=23, fallback=485), "routing")
    require(stock == scoped and stock["exit_code"] == 0, "changed upstream outcome")
    require(stock["counts"] == dict(passed=1045, skipped=0, failed=0), "test counts")
    require(len(stock["files"]) == 7 and valid(stock["outcome_sha256"]), "upstream suites")
    require([w[3] for w in stock["warnings"]] == ["FITSFixedWarning"] * 3, "warnings")


def mutations(doc):
    path = ("samples", 0, "arms", "current", "reduction", 0)
    for keys, bad in [
        (("samples", 2, "order"), list("abcd")),
        (("gate", "reduction", "warnings"), ["new warning"]),
        ((*path, "wall"), 0),
        ((*path, "route"), [1, 0, 8]),
        ((*path, "output"), "0" * 64),
        (("warmup", "control", "reduction"), []),
    ]:
        clone = deepcopy(doc)
        pointer = clone
        for key in keys[:-1]:
            pointer = pointer[key]
        pointer[keys[-1]] = bad
        try:
            calls("guide", clone)
        except ValueError:
            continue
        raise AssertionError(f"accepted {keys}")


def verify():
    for name, checksum in PUBLIC.items():
        code = (HERE / (name + ".json")).read_bytes()
        require(digest(code) == checksum and canonical(read(name)) == code, "job " + name)
    for name, checksum in LOCAL.items():
        require(sha(HERE / (name + ".json")) == checksum, "local " + name)
    old = json.loads((HERE.parent / "development267/measurements.json").read_bytes())
    records = {key: read(key)[key] for key in BLOCKS}
    guide = records["guide"]
    total = 0
    for (tier, doc), last in zip(records.items(), old["records"][1:], strict=True):
        require(doc["sources"] == guide["sources"], "different sources")
        total += verify_tier(tier, doc, last["gate"]["arrays"]["astropy"])
    references(old["records"][0]["gate"]["arrays"]["astropy"], guide["gate"]["reduction"]["arrays"])
    diagnostic(records["medium"]["gate"]["gain"]["arrays"])
    upstream()
    mutations(guide)
    rows = series()
    require(rows[0]["stable"] and rows[0]["pairs"][0]["low"] < 100, "guide interpretation")
    chart = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', chart)
    require(match and json.loads(match[1]) == rows, "stale chart")
    print(f"{total} timed or warmup calls matched, two stock profiles and six rejections verified")


if __name__ == "__main__":
    verify()
