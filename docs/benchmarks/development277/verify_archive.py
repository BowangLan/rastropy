"""Audit the UTC evidence offline and test the checks against deliberate mutations."""

import hashlib
from copy import deepcopy

from archive import SETTINGS, reconstruct
from report import verdict
from run import HERE, digest, read, require


def reject(name, data):
    try:
        reconstruct(name, data)
    except ValueError:
        return
    raise AssertionError("alteration accepted")


def run():
    files = read(HERE / "hashes.json")
    require(set(files) >= {f"{k}.json" for k in SETTINGS}, "archive inventory")
    for name, expected in files.items():
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected, name)
    archives = {k: read(HERE / f"{k}.json") for k in SETTINGS}
    rows = {k: reconstruct(k, data) for k, data in archives.items()}
    for key, expected in (("local", 64), ("initial", 112), ("reused", 108)):
        require(sum(map(len, rows[key].values())) == expected, "worker count")
    calls = rows["local"]["adapted"][3]["calls"]
    require(["time.utc_offset", "rust", "add", 4512] in calls, "UTC additions")
    require(["time.utc_offset", "rust", "subtract", 103] in calls, "UTC subtractions")
    for name, archive in archives.items():
        for key, value in (("code", {}), ("versions", []), ("replay", "x")):
            altered = deepcopy(archive)
            altered[key] = value
            reject(name, altered)
        altered = deepcopy(archive)
        altered["cases"]["large"]["records"].pop()
        reject(name, altered)
        altered = deepcopy(archive)
        altered["cases"]["medium"]["records"][7]["elapsed_ns"] += 1
        reject(name, altered)

    # Re-sign the individual local process to exercise content checks too.
    archive = archives["local"]

    def change(case, i, field, value):
        altered = deepcopy(archive)
        row = deepcopy(rows["local"][case][i])
        row[field] = value
        record = altered["cases"][case]["records"][i]
        record[field] = value
        record["signature"] = digest(row)
        reject("local", altered)

    change("original", 3, "calls", [])
    change("super", 3, "calls", [["time.utc_offset", "rust", "add", 1]])
    change("large", 4, "elapsed_ns", 0)
    change("medium", 1, "native", rows["local"]["medium"][3]["native"])
    change("medium", 2, "adapter", rows["local"]["medium"][3]["adapter"])
    change("medium", 3, "adapter", "0" * 64)
    change("medium", 5, "round", 99)
    change("adapted", 3, "figures", [])
    change("medium", 10, "calls", calls)
    change("large", 1, "source", "0" * 64)
    for field in ("tables", "caches", "constraints", "warnings", "scores"):
        altered = deepcopy(archive)
        group = altered["cases"]["adapted"]
        if field == "caches":
            group["output"][field][-1][-1] = "0" * 64
        else:
            group["output"][field][-1] = "0" * 64
        for record, row in zip(group["records"], rows["local"]["adapted"], strict=True):
            out = dict(group["output"], figures=row["output"]["figures"])
            record["signature"] = digest(dict(row, output=out))
        reject("local", altered)

    altered = deepcopy(archives["reused"])
    altered["diagnostics"]["adapted"]["rows"][3]["output"]["tables"][-1] = "0" * 64
    reject("reused", altered)
    altered = deepcopy(archives["initial"])
    # A plausible new time with an updated row checksum must still disagree
    # with the digest emitted by the independent runner.
    row = rows["initial"]["medium"][7]
    record = altered["cases"]["medium"]["records"][7]
    record["elapsed_ns"] += 1
    record["signature"] = digest(dict(row, elapsed_ns=record["elapsed_ns"]))
    reject("initial", altered)

    require(verdict(False, 120, 105, 140) == "Inconclusive", "stock override")
    require(verdict(True, 110, 100, 120) == "Clears 100×", "threshold")
    require(verdict(True, 1.05, 1.01, 1.1) == "No clear change", "boundary")
    require(verdict(True, 0.8, 0.6, 0.9) == "Regression", "regression")
    print("Verified UTC process records, dispatch, schedule, controls and negative tests")


if __name__ == "__main__":
    run()
