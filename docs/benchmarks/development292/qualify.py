"""Compare each objective call in two independent, untimed tutorial executions."""

import hashlib
import json
import os
import platform
import subprocess
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from run import ROOT, download, sha, sources

TEST = ROOT / "tests/test_gammapy_sensitivity.py"


def digest(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def worker(mode):
    import runpy

    from astropy.utils import data, iers
    from worker import check, seen, statements

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    tools = runpy.run_path(str(TEST))
    r, a, state, array = (tools[k] for k in ("r", "a", "state", "array"))
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    groups = []
    pending = []
    original = a.Estimator.run
    trial = a._Search.trial
    current = mode == "current"

    def search(self, datasets):
        assert not pending
        result = original(self, datasets)
        assert pending
        groups.append(
            dict(
                root=digest(array(result)),
                after=digest(state(self, datasets)),
                trials=pending.copy(),
            )
        )
        pending.clear()
        print("search", len(groups), len(groups[-1]["trials"]), flush=True, file=sys.stderr)
        return result

    def capture(test, datasets, calculate):
        p = test.parameters[0]
        before = digest(array(p.value))
        answer = calculate()

        # Observe after the null hypothesis has been undone and before conversion to sigma.

        pending.append(
            [before, digest(array(answer)), digest(state(SimpleNamespace(parameter=p), datasets))]
        )
        return answer

    def stock(test, datasets):
        return capture(test, datasets, lambda: a._TS(test, datasets))

    def scoped(self):
        return capture(self.test, self.datasets, lambda: trial(self))

    a.Estimator.run = search
    if current:
        a._Search.trial = scoped
    else:
        a.Selection.ts_asimov = stock
    try:
        with (
            warnings.catch_warnings(record=True) as log,
            r.capture_dispatch() as routes,
            r.accelerate_gammapy_sensitivity() if current else nullcontext(),
        ):
            for code in statements(source):
                exec(code, env)
    finally:
        a.Estimator.run = original
        a.Selection.ts_asimov = a._TS
        a._Search.trial = trial
    assert not pending and len(groups) == 41
    calls = {"|".join(k): v for k, v in routes.items()}
    Path("trials.json").write_text(
        json.dumps(
            dict(
                groups=groups,
                warnings=seen(log),
                calls=calls,
                native=sha(Path(r._native.__file__)),
                facts=[float(env[k].total_stat) for k in ("result_joint", "result_stacked")],
            ),
            sort_keys=True,
            allow_nan=False,
        )
    )


def compare(out):
    download(Path(os.environ["GAMMAPY_DATA"]))
    result = []
    for mode in ("stock", "current"):
        dest = out / mode
        dest.mkdir(parents=True)
        with (dest / "stdout").open("xb") as f:
            subprocess.run(
                [sys.executable, "-sB", str(Path(__file__).resolve()), "--worker", mode],
                stdout=f,
                cwd=dest,
                check=True,
            )
        record = json.loads((dest / "trials.json").read_bytes())
        record["stdout"] = sha(dest / "stdout")
        result.append(record)
    stock, current = result
    assert not stock.pop("calls")
    calls = current.pop("calls")
    assert sum(v for k, v in calls.items() if "|rust|" in k) > 0
    for i, (x, y) in enumerate(zip(stock["groups"], current["groups"], strict=True)):
        for j, (a, b) in enumerate(zip(x["trials"], y["trials"], strict=True)):
            assert a == b, (i, j, a, b)
        assert x == y, i
    assert stock == current
    groups = stock.pop("groups")
    # Count all stock trials, including extra iterations taken by the root solver.
    assert all(len(g["trials"]) >= 101 for g in groups)
    assert sum(len(g["trials"]) for g in groups) == sum(calls.values())
    for g in groups:
        trials = g.pop("trials")
        g["count"] = len(trials)
        g["columns"] = [digest(list(column)) for column in zip(*trials, strict=True)]
    report = dict(
        stock,
        searches=groups,
        sources=sources(),
        calls=calls,
        observer=sha(TEST),
        qualification=sha(Path(__file__)),
        python=sys.version,
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        platform=platform.platform(),
        run=os.environ.get("GITHUB_RUN_ID"),
    )
    (out / "qualification.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        compare(Path(sys.argv[1]).resolve())
