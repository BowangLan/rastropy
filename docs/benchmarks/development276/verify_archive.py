"""Validate the offline evidence and exercise failure paths of the verifier."""

import re
from copy import deepcopy

from fetch import WEEK
from report import ARCHIVE, HERE, SOURCE, analyze, chart, collect, digest, read, validate, verdict

from docs.benchmarks.development275.schedule import require, sha

NATIVE = "b035cd7ba617423d162cac0461f44b3132861df9c0cfeee428847e3e39159b76"
REVISION = "a8cd8b5f7e4a730f27946c15e3a814c90cec2878"


def upstream(data):
    require(data["driver"] == sha(HERE / "upstream.py"), "upstream worker")
    for mode in ("stock", "scope"):
        record = data[mode]
        require(record["mode"] == mode and record["status"] == 0, "upstream run")
        require(record["version"] == "7.2.4" and digest(record["xml"]), "upstream input")
    require(data["stock"]["audit"] is None, "upstream stock")
    require(data["scope"]["audit"] == dict(hits=4595, fallbacks=0, restored=True), "upstream scope")
    outcomes = data["common"]
    expected = {"passed": 3122, "pytest.skip": 154, "pytest.xfail": 14}
    require({k: x["count"] for k, x in outcomes.items()} == expected, "upstream test inventory")
    require(all(digest(x["sha256"]) for x in outcomes.values()), "upstream test names")


def crab(data):
    a, b = data["stock"], data["scoped"]
    require(data["lock"] == sha(HERE / "consumer/uv.lock"), "consumer lock")
    require(data["fits_hdus"] == 112, "FITS inventory")
    ident = a["identity"]
    require(ident["script"] == sha(HERE / "crab.py"), "worker")
    require(ident["observer"] == sha(HERE / "capture.py"), "observer")
    require(ident["source"] == read(HERE / "inputs.json")["spectral_analysis.py"][1], "source")
    require(ident["role"] == "A" and ident["native"] is None and ident["mode"] == "gate", "arm")
    require(b["identity"] == dict(ident, role="C", native=NATIVE), "build")
    for key in ("stdout", "selected", "plots", "stats", "warnings", "science_arrays"):
        require(a[key] == b[key], key)
    require(
        a["selected"] == read(HERE / "reference.json") and len(a["selected"]) == 19, "reference"
    )
    require(len(set(a["science_arrays"])) == 152 and len(a["plots"]) == 8, "science inventory")
    require(a["stats"] == [86.11856659141594, 8.19809348750123], "joint and stacked fits")
    require(a["calls"] == {} and a["metadata"] is None, "stock")
    m = b["metadata"]
    require(m["hits"] > 0 and m["restored"] is True and m["fallbacks"] == 0, "scope")
    require(b["calls"] == {"metadata.deepcopy|rust|": m["hits"]}, "dispatch count")
    require(len(a["files"]) == 5 and a["files"].keys() == b["files"].keys(), "products")
    for k in ("files", "raw_checkpoints"):
        require(a[k].keys() == b[k].keys(), "inventory")
        for row in (a, b):
            require(all(digest(x) for x in row[k].values()), k)
    require(a["raw_checkpoints"].keys() == a["selected"].keys(), "checkpoints")
    require(
        set(data["differences"])
        <= {"generated name", "creation jd1", "creation jd2", "CREATED", "CHECKSUM"},
        "unclassified difference",
    )


def reject(check, sample, path, value):
    altered = deepcopy(sample)
    node = altered
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    try:
        check(altered)
    except ValueError:
        return
    raise AssertionError(f"accepted change to {path}")


def verify():
    require(WEEK[1] == SOURCE, "weekly file")
    tests = read(HERE / "upstream.json")
    upstream(tests)
    reject(upstream, tests, ["common", "passed", "count"], 3121)
    reject(upstream, tests, ["scope", "audit", "restored"], False)
    data = read(HERE / "crab.json")
    crab(data)
    reject(crab, data, ["scoped", "stats", 1], 0.0)
    reject(crab, data, ["scoped", "metadata", "fallbacks"], 1)
    reject(crab, data, ["stock", "science_arrays", 0], "missing")
    reject(crab, data, ["scoped", "identity", "native"], "0" * 64)
    reject(crab, data, ["differences", "counts"], 2)
    cases = collect(ARCHIVE)
    require(cases[0]["binary"] == NATIVE and cases[0]["host"]["revision"] == REVISION, "release")
    first = cases[0]

    def check(x):
        validate(x, "medium", "events")

    for path, value in (
        (["host", "cpus"], [0, 1]),
        (["file"], "0" * 64),
        (["worker"], "0" * 64),
        (["n"], 1),
        (["result", "source", 1], "0" * 64),
        (["result", "records"], first["result"]["records"][:-1]),
        (["result", "records", 2, "hits"], 0),
        (["result", "records", 4, "total_ns"], 0),
        (["result", "records", 8, "round"], 1),
        (["result", "records", 10, "digest"], "0" * 64),
    ):
        reject(check, first, path, value)
    require(verdict(False, 170, 150, 190) == "Inconclusive", "unstable repeat")
    require(verdict(True, 150, 100, 170) == "Clears 100×", "threshold")
    require(verdict(True, 1.05, 1.01, 1.06) == "No clear change", "gain boundary")
    require(verdict(True, 0.89, 0.85, 0.91) == "Regression", "regression")
    text = (HERE / "results.html").read_text()
    (payload,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', text)
    require(payload == chart([analyze(x) for x in cases]), "chart")
    interrupted = read(HERE / "interruption.json")
    require(interrupted["driver_exit"] == 143 and interrupted["cause"] is None, "interruption")
    require(interrupted["partial_worker"] == ["list 0 checked"], "partial log")
    require(interrupted["partial_result_saved"] is False, "partial result")
    require(interrupted["completed_workers"] == 9, "preceding workers")
    labels = [x["size"] + "-" + x["kind"] for x in cases]
    require(interrupted["first_log"][1::3] == labels[:10], "initial batch")
    require(interrupted["resume_cases"] == labels[9:], "resumption")
    manifest = read(HERE / "hashes.json")
    files = [*ARCHIVE.glob("*.json")]
    files.extend(
        HERE / name
        for name in ("crab.json", "upstream.json", "reference.json", "interruption.json")
    )
    require(manifest == {str(f.relative_to(HERE)): sha(f) for f in files}, "archive hashes")
    print("Upstream, Crab and Fermi evidence, rejection tests and chart data passed")


if __name__ == "__main__":
    verify()
