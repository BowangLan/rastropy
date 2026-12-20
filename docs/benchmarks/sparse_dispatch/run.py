"""Replay the frozen sparse survey in six independent interpreters."""

import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, read
from docs.benchmarks.sparse_dispatch import study
from docs.benchmarks.variability import study as survey
from docs.benchmarks.variability.run import wheel


def identity(out, tier):
    binaries = wheel(out / "current")
    dispatch = {}
    names = (study.HERE / "sources.txt").read_text().splitlines()
    for engine in ("current", "prior"):
        site = out / engine / "site"
        (lib,) = (site / "rastropy").glob("_native*.so")
        require(sha(lib) == binaries["native"], "native differs")
        require(not any(site.rglob("*.pyc")), "unexpected bytecode")
        for path in names:
            if path.startswith("src/"):
                actual = sha(site / path.removeprefix("src/"))
                wanted = sha(ROOT / path)
                if path == study.DISPATCH:
                    dispatch[engine] = actual
                    if engine == "prior":
                        wanted = study.EARLIER
                require(actual == wanted, path)
    return dict(
        tier=tier,
        host=host(),
        sources=study.sources(),
        baseline=study.BASELINE,
        dispatch=dispatch,
        binaries=binaries,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        size=survey.n_sources(tier),
    )


def run(out, tier):
    require(__debug__ and "rastropy" not in sys.modules, "parent")
    target = out / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing result")
    info = identity(out, tier)
    expected = study.reference(tier)
    doc = dict(**info, workers={}, rounds=[], complete=False)
    print("Machine", canonical(info).decode(), flush=True)
    children = {}
    try:
        for arm, engine in study.ARM.items():
            folder = out / engine if engine else out
            search = [folder / "site", ROOT] if engine else [ROOT]
            command = [sys.executable, "-BPs", str(survey.HERE / "run.py"), str(folder), tier]
            proc = children[arm] = subprocess.Popen(
                [*command, "rust" if engine else "stock"],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, search))),
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            record = doc["workers"][arm] = read(proc)
            require(
                record["host"] == info["host"]
                and record["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
                "worker stack",
            )
            require(record["reference"] == doc["workers"]["stock"]["reference"], "modules")
        with (out / f"{tier}.jsonl").open("xb") as journal:
            journal.write(canonical(doc) + b"\n")
            for i, order in enumerate(study.schedule(tier)):
                row = dict(order=order, draw=i, warmup=i == 0, arms={})
                for arm in order:
                    proc = children[arm]
                    proc.stdin.write(f"{i}\n")
                    proc.stdin.flush()
                    result, values = read(proc)
                    require(
                        result == row.setdefault("outcome", result), (tier, i, arm, "output drift")
                    )
                    row["arms"][arm] = values
                    print(
                        tier,
                        i,
                        arm,
                        "matched",
                        round(sum(v[0] for v in values["timings"]) / 1e9, 4),
                        "s",
                        flush=True,
                    )
                study.check_round(row, tier, i, order, expected)
                doc["rounds"].append(row)
                journal.write(canonical(row) + b"\n")
                journal.flush()
        for proc in children.values():
            proc.stdin.write("stop\n")
            proc.stdin.flush()
            require(proc.wait(timeout=60) == 0, "shutdown")
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    require(identity(out, tier) == info, "changed host, source or wheel")
    doc["complete"] = True
    study.verify(doc)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(tier, "complete", sha(target), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
