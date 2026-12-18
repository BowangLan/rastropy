"""Unscored stock-only attribution probe for the 262,144-sample fit."""

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development281"))
from blas_probe import initialize, library  # noqa: E402
from run import host, observe, require, s, sha, solar  # noqa: E402


def trial(folder, tag):
    init = initialize(tag[0] == "1", tag[1] == "1")
    tasks, state = solar(folder)
    m, residual, solver = tasks["fit"]()
    obs = dict(
        fit=observe("fit", (m, residual, solver)),
        basis=observe("basis", tasks["basis"]()),
        values=observe("values", tasks["values"]()),
    )
    require("rastropy" not in sys.modules, "stock isolation")
    for pkg in ("numpy", "scipy"):
        require(init[pkg] == library(pkg), "core")
    print(
        json.dumps(
            dict(
                tag=tag,
                libraries=init,
                inputs=state(),
                observed=obs,
                coefficients=m.parameters.tolist(),
                singular=solver["singular_values"].tolist(),
            )
        )
    )


def parent(folder):
    import numpy as np

    x, y, _ = s._solar(folder / "solar", "large")
    np.save(folder / "x.npy", x)
    np.save(folder / "y.npy", y)
    cases = []
    for tag in ("00", "10", "01", "11"):
        raw = subprocess.check_output([sys.executable, "-Bs", __file__, str(folder), tag])
        cases.append(json.loads(raw))
    record = dict(
        host=host(),
        atlas=sha(folder / "solar"),
        script=sha(Path(__file__)),
        helper=sha(HERE.parent / "development281/blas_probe.py"),
        cases=cases,
    )
    (folder / "probe.json").write_text(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    require("OPENBLAS_CORETYPE" not in os.environ, "override")
    (parent if len(sys.argv) == 2 else trial)(Path(sys.argv[1]), *sys.argv[2:])
