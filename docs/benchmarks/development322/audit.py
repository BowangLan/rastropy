"""Replay every sensitivity trial with a separate scalar check of every grid cell."""

import hashlib
import json
import os
import platform
import subprocess
import sys
from functools import partial
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = HERE.parent / "development292"
sys.path.insert(0, str(PRIOR))
import qualify  # noqa: E402


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def worker(mode):
    import rastropy as rt
    from rastropy import _gammapy_grid as grid

    check(rt._native.build_info()["profile"] == "release", "requires release build")
    original = grid.prepare
    scans = []

    def observe(plan, x, value, expected):
        entries = original(plan, x, value, expected)
        check(entries is not None, "grid declined")
        dig = hashlib.sha256()
        for norm, (ts, sigma) in entries.items():
            scalar = grid.sensitivity._statistic(plan, norm)
            check(scalar.tobytes() == ts.tobytes(), "trial statistic")
            check(grid._SIGMA(scalar).tobytes() == sigma.tobytes(), "significance")
            dig.update(norm.hex().encode() + ts.tobytes() + sigma.tobytes())
        scans.append([len(x), len(entries), dig.hexdigest()])
        return entries

    with (
        patch.object(grid, "prepare", observe),
        patch.object(
            rt,
            "accelerate_gammapy_sensitivity",
            partial(rt.accelerate_gammapy_sensitivity, batch=True),
        ),
    ):
        qualify.worker(mode)
    Path("scans.json").write_text(json.dumps(scans))


def compare(out):
    arms = []
    for role in ("stock", "current"):
        dest = out / role
        record = json.loads((dest / "trials.json").read_bytes())
        record["stdout"] = sha((dest / "stdout").read_bytes())
        arms.append(record)
    stock, current = arms
    check(not stock.pop("calls"), "stock calls")
    calls = current.pop("calls")
    check(stock == current, "trial values, state, roots, warnings, fits or streams differ")
    groups = stock.pop("groups")
    check(len(groups) == 41, "searches")
    for g in groups:
        trials = g.pop("trials")
        g["count"] = len(trials)
        g["columns"] = [qualify.digest(list(col)) for col in zip(*trials, strict=True)]
        check(len(trials) >= 101, "short scan")
    check(sum(calls.values()) == sum(t["count"] for t in groups), "trial count")
    scans = json.loads((out / "current/scans.json").read_bytes())
    check(len(scans) == 41 and sum(s[1] for s in scans) > 3000, "scan coverage")
    paths = [
        Path(__file__),
        qualify.TEST,
        PRIOR / "qualify.py",
        PRIOR / "worker.py",
        PRIOR / "inputs.json",
        PRIOR / "consumer/uv.lock",
        ROOT / "rust/src/asimov.rs",
        ROOT / "src/rastropy/_gammapy_grid.py",
        ROOT / "src/rastropy/_gammapy_sensitivity.py",
    ]
    return dict(
        stock,
        searches=groups,
        calls=calls,
        scans=scans,
        python=sys.version,
        platform=platform.platform(),
        sources={str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths},
    )


def main(out):
    from run import download

    download(Path(os.environ["GAMMAPY_DATA"]))
    procs = []
    for mode in ("stock", "current"):
        dest = out / mode
        dest.mkdir(parents=True)
        with (dest / "stdout").open("xb") as stdout, (dest / "stderr").open("xb") as stderr:
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-sB", str(Path(__file__).resolve()), "--worker", mode],
                    cwd=dest,
                    stdout=stdout,
                    stderr=stderr,
                )
            )
    codes = [proc.wait() for proc in procs]
    check(codes == [0, 0], codes)
    report = compare(out)
    (out / "audit.json").write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
    print(
        sum(report["calls"].values()),
        "matched trials,",
        sum(t[1] for t in report["scans"]),
        "scalar cross-checks",
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        main(Path(sys.argv[1]).resolve())
