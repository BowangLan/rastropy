"""Run six independent workers. Read the catalog event dates after prediction."""

import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.infrared_survey import check, convert, signals, study
from docs.benchmarks.infrared_survey.study import ARM, HERE


def binaries(out):
    (wheel,) = (out / "wheels").glob("*.whl")
    (lib,) = (out / "site/rastropy").glob("_native*.so")
    require(not any((out / "site").rglob("*.pyc")), "cached code")
    for k in (HERE / "sources.txt").read_text().splitlines():
        if k.startswith("src/"):
            path = out / "site" / k.removeprefix("src/")
            require(sha(path) == sha(ROOT / k), k)
    return dict(wheel=sha(wheel), native=sha(lib))


def identity(out):
    return dict(
        sources=study.sources(),
        binaries=binaries(out),
        inputs=check.initial(out / "inputs.fits"),
        host=host(),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
    )


def ask(proc, kind, i):
    proc.stdin.write(f"{kind} {i}\n")
    proc.stdin.flush()
    result, choices, values = read(proc)
    require(result["predictions"] == digest(canonical(choices)), "candidate record")
    require(values["digest"] == digest(canonical(result)), "result record")
    return result, choices, values


def timing(doc, children, journal):
    high = dict.fromkeys(ARM, 0)
    for i, order in enumerate(study.schedule(doc["smoke"])):
        row = dict(order=order, index=i, warmup=i == 0, values={})
        for arm in order:
            result, choices, values = ask(children[arm], "round", i)
            require(doc.setdefault("observed", result) == result, ("timed outcome", i, arm))
            require(doc.setdefault("choices", choices) == choices, ("timed choices", i, arm))
            row["values"][arm] = values
        study.check_round(row, i, order, high, doc["observed"])
        doc["rounds"].append(row)
        journal.write(canonical(row) + b"\n")
        journal.flush()
        print("Round", i, "matched", flush=True)


def controls(doc, children, journal):
    predictions = []
    for i in range(1, (1 if doc["smoke"] else signals.TRIALS) + 1):
        row = dict(index=i, arms={})
        pair = None
        for arm in ("stock", "rust"):
            result, choices, values = ask(children[arm], "shuffle", i)
            study.check_outcome(result, doc["inputs"])
            if pair is None:
                pair = choices
            require(
                choices == pair and row.setdefault("outcome", result) == result, ("control", i, arm)
            )
            row["arms"][arm] = {k: values[k] for k in ("digest", "rust")}
        predictions.append(pair)
        doc["shuffled"].append(row)
        journal.write(canonical(row) + b"\n")
        journal.flush()
        print("Permutation", i, "matched", flush=True)
    return predictions


def collect(out, smoke, info):
    doc = dict(**info, smoke=smoke, workers={}, rounds=[], shuffled=[], complete=False)
    children = {}
    try:
        for arm, engine in ARM.items():
            search = [ROOT] if engine == "stock" else [out / "site", ROOT]
            proc = children[arm] = subprocess.Popen(
                [sys.executable, "-BPs", str(HERE / "worker.py"), str(out), arm, engine],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, search))),
                cwd=out,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            doc["workers"][arm] = read(proc)
        study.check_workers(doc)
        with (out / "journal.jsonl").open("xb") as j:
            j.write(canonical(doc) + b"\n")
            timing(doc, children, j)
            trials = controls(doc, children, j)
        for proc in children.values():
            proc.stdin.write("stop\n")
            proc.stdin.flush()
            require(proc.wait(timeout=60) == 0, "shutdown")
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    return doc, trials


def run(out, tier):
    require(__debug__ and tier in ("full", "smoke") and "rastropy" not in sys.modules, "parent")
    target = out / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=False)
    convert.build(out / "inputs.fits", *convert.source(HERE))
    info = identity(out)
    print("Machine", canonical(info["host"]).decode(), flush=True)
    doc, trials = collect(out, tier == "smoke", info)
    require(identity(out) == info, "source, inputs or build changed")
    labels = convert.labels(HERE)
    doc["scores"] = signals.scores(doc["choices"], trials, labels)
    doc["complete"] = True
    study.verify(doc, labels)
    with target.open("xb") as dest:
        dest.write(canonical(doc) + b"\n")
    print("Complete", sha(target), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
