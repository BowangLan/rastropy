"""Supplementary Astroplan experiment with slot-level values in the unscored round."""

import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from unittest.mock import patch

from measure import ENV, HERE, ROOT, SOURCES, VERSIONS, code, observing, previous, require, sha

from benchmarks import observing_schedule as guide

CASE = "adapted"
JOBS = previous.plan(CASE)
REFERENCE = previous.HERE / "reused.json"


@contextmanager
def record_slots(log):
    import numpy as np

    snapshot, array, digest = guide.snapshot, guide.array, guide.digest

    def observe(schedule):
        entries = []
        payloads = {}

        def describe(v):
            result = array(v)
            a = np.asarray(v)
            if not a.dtype.hasobject:
                payloads[result[6]] = a.tobytes().hex()
            return result

        def keep(values):
            entries.append(values)
            return digest(values)

        with patch.object(guide, "array", describe), patch.object(guide, "digest", keep):
            summary = snapshot(schedule)
        log.append(dict(rows=entries[-1], values=payloads))
        return summary

    with patch.object(guide, "snapshot", observe):
        yield


def inspect_slots(row):
    observed = row["slots"]
    require(len(observed) == 10, "schedule count")
    for (_, n, _, key), snapshot in zip(row["output"]["schedules"], observed, strict=True):
        require(len(snapshot["rows"]) == n and guide.digest(snapshot["rows"]) == key, "slot rows")
        for digest, raw in snapshot["values"].items():
            require(hashlib.sha256(bytes.fromhex(raw)).hexdigest() == digest, "slot bytes")


def worker(folder, i):
    log = []
    with record_slots(log) if JOBS[i][0] == 0 else nullcontext():
        r = previous.worker(CASE, i, folder)
    r["slots"] = log
    if JOBS[i][0] == 0:
        inspect_slots(r)
    return r


def signatures():
    d = previous.read(REFERENCE)["diagnostics"][CASE]["result"]
    require(len(set(d["signatures"])) == 1 and len(d["signatures"]) == 4, "historical comparison")
    require(d["changed_reference_fields"] == ["schedules"], "historical difference")
    return d["prior_reference"], d["signatures"][0]


def sources():
    return {
        **code(),
        **{
            str(p.relative_to(ROOT)): sha(p)
            for p in (REFERENCE, HERE / "slots.py", HERE / "slots.sh")
        },
    }


def validate(data, *, complete=True):
    rows = data["records"]
    require(
        len(rows) == len(JOBS) if complete else 0 < len(rows) <= len(JOBS), "incomplete schedule"
    )
    require(data["code"] == sources(), "measurement source")
    reference = signatures()
    pixels = {}
    first = None
    natives = {}
    for i, r in enumerate(rows):
        rnd, arm = JOBS[i]
        h = r["host"]
        require((r["case"], r["arm"], r["number"], r["round"]) == (CASE, arm, i, rnd), "order")
        require(h == rows[0]["host"] and h["environment"] == ENV and len(h["cpus"]) == 1, "host")
        require(h["python"] == "3.12.16" and r["versions"] == VERSIONS, "versions")
        require(r["code"] == previous.scripts() and r["replay"] == observing.code(), "worker")
        require(r["source"] == guide.SOURCE[0] and r["cpu_ns"] is None, "source")
        require(
            all(type(r[k]) is int and r[k] > 0 for k in ("elapsed_ns", "peak_kib")), "measurements"
        )
        if arm in SOURCES:
            require(r["adapter"] == SOURCES[arm] and observing.valid_hash(r["native"]), "adapter")
            require(natives.setdefault(arm, r["native"]) == r["native"], "changed binary")
            require(bool(r["calls"]) == (rnd == 0), "dispatch instrumentation")
            if rnd == 0:
                calls = {(op, b, c): n for op, b, c, n in r["calls"]}
                require(calls["observing.epv00", "rust", "reuse"] > 0, "observing calls")
                for op, mode in (("time.day_array", "add"), ("time.day_scalar", "divide")):
                    require(
                        (calls.get((op, "rust", mode), 0) > 0) == (arm == "current"), "split calls"
                    )
        else:
            require(not r["calls"] and r["native"] is r["adapter"] is None, "stock isolation")
        out = observing.check_schedule(r["output"], True, pixels)
        if i == 0:
            require(previous.digest(out) in reference, "unseen stock reference")
            first = out
        require(out == first, "within-host difference")
        if rnd == 0:
            inspect_slots(r)
            require(r["slots"] == rows[0]["slots"], "different individual slots")
        else:
            require(not r["slots"], "timed observer")
    if len(natives) == 2:
        require(len(set(natives.values())) == 2, "same build")
    return previous.digest(first)


def drive(folder):
    raw = folder / "raw"
    raw.mkdir()
    data = dict(code=sources(), records=[])
    for i, (_, arm) in enumerate(JOBS):
        roots = ([folder / arm] if arm in SOURCES else []) + [ROOT, previous.HERE]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, roots)))
        subprocess.run([sys.executable, "-sB", __file__, str(folder), str(i)], env=env, check=True)
        data["records"].append(previous.read(raw / f"{i}.json"))
        signature = validate(data, complete=False)
        print(i, arm, signature, "verified", flush=True)
    validate(data)
    (folder / "measurements.json").write_text(
        json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    if len(sys.argv) == 3:
        index = int(sys.argv[2])
        value = worker(dest, index)
        (dest / "raw" / f"{index}.json").write_text(json.dumps(value, allow_nan=False))
    else:
        drive(dest)
