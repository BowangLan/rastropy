"""Verify historical controls, state, stock variability and analysis offline."""

import json
import math
import struct
from copy import deepcopy

import report
import slots
import stock
from measure import HERE, SIZES, SOURCES, code, observing, previous, require, sha, validate

INITIAL = "6d63858b6cfd26185ba46e3f9b223d01bf2e0b71"
SLOT_RUN = "64bf508b8615ede83e3731c5a11005dea80d0b7d"
DIAGNOSTIC = "be1b66722bde678a663d3b0e57ace02ba8d2b009"


def reject(check, reason):
    try:
        check()
    except ValueError as e:
        require(str(e) == reason, f"expected {reason}, received {e}")
    else:
        raise AssertionError(f"accepted invalid record for {reason}")


def normalized(w):
    return observing.check_schedule(w["output"], True, {})


def check_difference(a, b):
    # Replace only the two slew entries. Requiring complete equality after
    # this substitution excludes changes anywhere else in the snapshots.
    old = deepcopy(a["slots"])
    new = b["slots"]
    obs = normalized(a)
    for j in (3, 5):
        left, right = old[j], new[j]

        def slew(snapshot):
            row = snapshot["rows"][15]
            key, entry = row[9][0]
            require(row[5] == "TransitionBlock" and key == "slew_time", "slot identity")
            require(entry[:6] == ["Quantity", "s", "<f8", [], [], 1283], "slew descriptor")
            raw = bytes.fromhex(snapshot["values"][entry[6]])
            return entry, struct.unpack("<d", raw)[0]

        x, u = slew(left)
        y, v = slew(right)
        require(u == 56.38383896817553 and v == math.nextafter(u, 0.0), "adjacent seconds")
        left["values"].pop(x[6])
        x[6] = y[6]
        left["values"][x[6]] = right["values"][y[6]]
        obs["schedules"][j][-1] = slots.guide.digest(left["rows"])
    require(old == new, "other slot change")
    require(obs == normalized(b), "other schedule change")


def schedule():
    historical, alternate = slots.signatures()
    failed = previous.read(HERE / "adapted01.json")["incomplete"]
    require(list(failed) == ["0"], "stopped after first worker")
    first = failed["0"]
    require(first["host"]["revision"] == INITIAL and first["arm"] == "stock", "failed job")
    job = dict(case="adapted", code=code(), records=[first])
    reject(lambda: validate(job, complete=False), "reference observations")
    require(previous.digest(normalized(first)) == alternate, "did not reproduce later stock")

    a = previous.read(HERE / "local-stock.json")
    b = previous.read(HERE / "local-current.json")
    require(stock.check_stock(a) == historical and a["host"]["revision"] == INITIAL, "local stock")
    slots.inspect_slots(b)
    require(
        b["host"] == a["host"] and b["arm"] == "current" and b["adapter"] == SOURCES["current"],
        "local build",
    )
    require(b["slots"] == a["slots"] and normalized(a) == normalized(b), "local mismatch")
    require(["time.day_scalar", "rust", "divide", 5070] in b["calls"], "local routing")

    stocks = []
    for k, sign in (("noble", historical), ("latest", alternate)):
        data = previous.read(HERE / f"{k}.json")
        require(stock.validate(data) == [sign] * 6, "stock control")
        rows = data["records"]
        require(rows[0]["host"]["revision"] == DIAGNOSTIC, "stock revision")
        require(len({tuple(w["enabled"]) for w in rows}) == 3, "dispatch settings")
        require(all(w["slots"] == rows[0]["slots"] for w in rows), "stock slots")
        stocks.append(rows[0])
    require(stocks[0]["host"]["model"] == stocks[1]["host"]["model"], "processor model")
    require(stocks[0]["slots"] == a["slots"], "local comparison")
    check_difference(*stocks)

    data = previous.read(HERE / "adapted.json")
    require(slots.validate(data) == alternate, "supplementary reference")
    rows = data["records"]
    require(rows[0]["host"]["revision"] == SLOT_RUN, "timed revision")
    require(
        normalized(rows[0]) == normalized(first) and rows[0]["slots"] == stocks[1]["slots"],
        "timed match",
    )
    require(len({w["native"] for w in rows if w["native"]}) == 2, "distinct builds")
    seen = {}
    for w in rows:
        for i, (order, _, _) in enumerate(w["output"]["figures"]):
            seen.setdefault((i, tuple(order)), set()).add(w["arm"])
    require(
        len(seen) == 16 and all(v == set(previous.ARMS) for v in seen.values()), "plot coverage"
    )
    rows[4]["output"]["schedules"][3][-1] = a["output"]["schedules"][3][-1]
    reject(lambda: slots.validate(data), "within-host difference")
    sample = rows[0]["slots"][3]
    entry = sample["rows"][15][9][0][1]
    sample["values"][entry[6]] = "00" * 8
    reject(lambda: slots.inspect_slots(rows[0]), "slot bytes")
    sample["rows"][15][3] = None
    reject(lambda: slots.inspect_slots(rows[0]), "slot rows")


def main():
    manifest = previous.read(HERE / "hashes.json")
    require(
        {p.name: sha(p) for p in HERE.glob("*.json") if p.name != "hashes.json"} == manifest,
        "file digests",
    )
    for k in ("original", *SIZES):
        data = previous.read(HERE / f"{k}.json")
        validate(data)
        require(
            data["case"] == k and data["records"][0]["host"]["revision"] == INITIAL, "first run"
        )
    schedule()
    altered = previous.read(HERE / "medium.json")
    rows = altered["records"]
    rows[-1]["output"]["arrays"][-1][-1] = "0" * 64
    reject(lambda: validate(altered), "reference observations")
    rows[-1]["elapsed_ns"] += 1
    reject(lambda: validate(altered), "clock summary")
    rows.pop()
    reject(lambda: validate(altered), "worker count")
    altered["code"] = {}
    reject(lambda: validate(altered), "job or source")

    # The current Fermi run added scalar dispatch without changing a decision.
    edge = previous.read(HERE / "boundaries.json")
    require(edge["calls"].pop(0) == ["time.day_scalar", "rust", "add", 3], "new UTC calls")
    require(edge == previous.read(previous.HERE / "boundaries.json"), "UTC behavior")
    projects = previous.read(HERE.parents[1] / "workflow-notes/project-results.json")["projects"]
    ledger = next(p for p in projects if p["id"] == "astroplan-apo-scheduling")["time_arithmetic"]
    pairs = report.records()[-1]["pairs"]
    for key, i in (("stock_over_current", 0), ("previous_over_current", 2), ("stock_control", 3)):
        require(ledger[key] == pairs[i], "project timing interval")
    page = (HERE / "results.html").read_text()
    require(
        page == report.chart(page)
        and json.dumps(report.records(), sort_keys=True, separators=(",", ":")) in page,
        "chart",
    )
    require(report.compare([100] * 8, [1] * 8)["decision"] == "At least 100×", "100× rule")
    require(
        report.compare([1.05] * 8, [1] * 8)["decision"] == "Inconclusive", "strict gain threshold"
    )
    unstable = previous.read(HERE / "medium.json")
    for r in unstable["records"][4:]:
        if r["arm"] == "control":
            r["elapsed_ns"] *= 2
            for pair in r["samples"]:
                pair[0] *= 2
    result = report.results("medium", unstable)
    require(
        not result["stable"] and all(p["decision"] == "Inconclusive" for p in result["pairs"][:-1]),
        "control veto",
    )
    print("Verified 163 process records, both slew values, the rejection cases and control veto")


if __name__ == "__main__":
    main()
