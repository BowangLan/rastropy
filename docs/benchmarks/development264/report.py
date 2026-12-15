"""Refresh the self-contained timing page from verified local records."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent


def load(name):
    return json.loads((ROOT / name).read_bytes())


def verify_dispatch():
    small = load("grid/audited-medium.json")["results"][0]
    large = load("grid/super-verified.json")["results"][0]
    if small["source_sha256"] != large["source_sha256"]:
        raise ValueError("Audited sources differ")
    for size, row in ((64, small), (17940, large)):
        counts = [(d["backend"], d["calls"]) for d in row["dispatch"]]
        if row["elements"] != size or counts != [("astropy", 1), ("cache", size - 1)]:
            raise ValueError("Unexpected CGS conversion counts")
        for parity in (row["parity"], row["algorithm_controls"]["local_import"]["parity"]):
            if parity != {
                "status": "passed_on_benchmark_input",
                "rtol": 0,
                "atol": 0,
                "warnings": [],
            }:
                raise ValueError("Incomplete byte comparison")
    if small["aa_screen"] != "failed" or small["performance_verdict"] != "inconclusive":
        raise ValueError("Medium run failed the stock repeat screen")
    if large["status"] != "validated" or large["performance_measured"] is not False:
        raise ValueError("Super run is validation only")
    for name, last in (("timing", "worker_completed"), ("coordinator", "case_completed")):
        path = ROOT / "grid" / large["event_journals"][name]
        events = [json.loads(line) for line in path.read_bytes().splitlines()]
        if [event["sequence"] for event in events] != list(range(len(events))):
            raise ValueError("Nonconsecutive event sequence")
        if events[-1]["event"] != last:
            raise ValueError("Incomplete event journal")


def pairs():
    verify_dispatch()
    for profile in ("lensing", "radio"):
        subprocess.run(
            [sys.executable, "-B", "-S", "compare.py", "../raw"],
            cwd=ROOT / profile,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    cases = {"lens": [], "hi": [], "hhli": []}
    for label in ("a", "b"):
        lens = [load(f"raw/{arm}-{label}.json") for arm in ("stock", "reuse")]
        cases["lens"].append([label.upper(), *(r["ns"]["total"] for r in lens)])
        radio = [load(f"raw/radio-{arm}-{label}.json")["runs"] for arm in ("stock", "scoped")]
        for a, b in zip(*radio, strict=True):
            if a["iteration"]:
                key = "hhli" if a["hhli"] else "hi"
                cases[key].append(
                    [f"{label.upper()}{a['iteration']}", a["ns"]["total"], b["ns"]["total"]]
                )
    for name, suffix in (("medium", ""), ("large", "-large")):
        record = load(f"grid/proposals{suffix}.json")["results"][0]
        timing = record["timings"]
        stock, candidate = (timing[k]["seconds"] for k in ("astropy", "rastropy"))
        if median(stock) / median(candidate) != record["speedup"]:
            raise ValueError("Grid timing mismatch")
        if record["parity"]["status"] != "passed_on_benchmark_input":
            raise ValueError("Grid parity failure")
        cases[name] = [
            [str(i), round(s * 1e9), round(c * 1e9)]
            for i, (s, c) in enumerate(zip(stock, candidate, strict=True), 1)
        ]
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    html = ROOT / "results.html"
    before = html.read_text()
    prefix, rest = before.split('id="samples">')
    _, suffix = rest.split("</script>", 1)
    rows = json.dumps(pairs(), separators=(",", ":"))
    after = f'{prefix}id="samples">{rows}</script>{suffix}'
    if parser.parse_args().write:
        html.write_text(after)
    elif after != before:
        raise ValueError("Stale samples in results.html")
