"""Validate the original journal prefix and exclude lone, unpaired visits from totals."""

import json

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import study
from docs.benchmarks.eclipse_selection.completion.bridge import HERE, ORIGINAL, SOURCE
from docs.benchmarks.period_checks import check_window

REGISTER = json.loads((HERE / "interrupted.json").read_bytes())


def verify(raw, shard, matched, refit=False):
    lines = raw.splitlines(keepends=True)
    header, *entries = (json.loads(x) for x in lines)
    require(
        all(
            canonical(o) + b"\n" == line for o, line in zip((header, *entries), lines, strict=True)
        ),
        "canonical journal",
    )
    require(
        header["shard"] == shard and header["complete"] is False and header["pairs"] == [], "prefix"
    )
    require(header["run"] == "50666811563" and header["attempt"] == "1", "job")
    host = header["host"]
    require(
        host["revision"] == ORIGINAL and host["environment"] == ENV and len(host["cpus"]) == 1,
        "host",
    )
    require(header["sources"] == SOURCE and header["artificial"] is False, "study")
    orders = study.schedule(shard)
    require(len(matched) == len(entries) // 2 < len(orders), "incomplete or repeated pairs")
    seen = set()
    data = {}
    for j, record in enumerate(entries):
        i, case, arms = orders[j // 2]
        arm = arms[j % 2]
        require(record["host"] == host, "machine")
        stack = header.setdefault("stack", record["stack"])
        require(
            stack == record["stack"] and stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack"
        )
        if arm == "stock":
            require(record["native"] is record["build"] is None, "stock")
        else:
            b = record["build"]
            require(header.setdefault("build", b) == b and b["profile"] == "release", "build")
            require(
                not b["fast_math"] and b["kernel_threads"] == 1 and not b["debug_assertions"],
                "flags",
            )
            require(
                b["opt_level"] == "3" and record["native"] == header["binaries"]["native"], "wheel"
            )
        if i not in data:
            data[i] = study.rows(i, False)
        series, meta = study.inputs(i, case, *data[i], False)
        science, visit = record["science"], record["visit"]
        study.check_science(science, series, meta)
        study.check_visit(visit, arm, science)
        require(visit["pid"] not in seen, "process reuse")
        seen.add(visit["pid"])
        if j % 2:
            require(canonical(entries[j - 1]["science"]) == canonical(science), "pair mismatch")
            block = dict(visits=[entries[j - 1]["visit"], visit], science=science)
            require(digest(canonical(block)) == matched[j // 2], "hosted digest")
            if refit:
                for band, result in science["bands"].items():
                    check_window(band, series.time, series.flux, result)
            header["pairs"].append(block)
    return header, entries[-1:] if len(entries) % 2 else []


def read(shard, refit=False):
    meta = REGISTER[f"{shard:02d}"]
    file = HERE / f"cohort{shard:02d}.jsonl"
    require(sha(file) == meta["journal"], "original journal")
    return verify(file.read_bytes(), shard, meta["matched"], refit)


if __name__ == "__main__":
    for key in REGISTER:
        doc, remainder = read(int(key), True)
        print(key, len(doc["pairs"]), "matched pairs", len(remainder), "unpaired visits")
