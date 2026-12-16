"""Check stock grids under independently selected NumPy and SciPy dispatch paths."""

import base64
import gzip
import itertools
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

from docs.benchmarks.development281.blas_probe import (
    FLAGS,
    canonical,
    initialize,
    library,
    require,
    sha,
)

HERE = Path(__file__).resolve().parent


def observe(folder, task, info):
    from importlib.metadata import version

    import numpy as np
    from lenstronomy.Cosmo.kde_likelihood import KDELikelihood
    from scipy.linalg import solve_triangular
    from study import CASES

    from examples.lens_posterior import load, scan

    name, file, checksum, n = CASES[task]
    path = folder / file
    require(sha(path.read_bytes()) == checksum, "data")
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        x, y = load(name, path)
        result = scan(name, x, y)
        # Reconstruct intermediate values with a second ordinary stock fit.
        pdf = KDELikelihood(x, y)._PDF_kernel
        factor = pdf.cho_cov
        white = solve_triangular(factor, pdf.dataset, lower=True).T
        require(white.shape == (n, 2), "sample shape")
        points = result[:, 1:3]
        queries = np.array([solve_triangular(factor, p[:, None], lower=True) for p in points])
        raw = np.array([pdf(p)[0] for p in points])
        logged = np.array([np.log(np.array([v]))[0] for v in raw])
        require(logged.tobytes() == result[:, -1].tobytes(), "second density calculation")
    require(not seen and np.isfinite(result).all(), "output")
    require("rastropy" not in sys.modules, "stock")
    for pkg in ("numpy", "scipy"):
        require(library(pkg) == info[pkg], "library change")
    require((version("lenstronomy"), version("astropy")) == ("1.14.0", "7.2.4"), "dependencies")
    require((version("numpy"), version("scipy")) == ("2.4.6", "1.17.1"), "numerics")
    return dict(
        grid=sha(result.tobytes()),
        values=result.tolist(),
        factor=sha(factor.tobytes()),
        white=sha(white.tobytes()),
        queries=sha(queries.tobytes()),
        raw=sha(raw.tobytes()),
        logp=sha(logged.tobytes()),
    )


def run(folder, tag):
    info = initialize(tag[0] == "1", tag[1] == "1")
    if tag == "detect":
        print(json.dumps(info))
        return
    from docs.benchmarks.development275.schedule import host

    record = dict(host=host(), info=info, tasks={})
    for task in ("medium", "large", "super"):
        record["tasks"][task] = observe(folder, task, info)
    (folder / f"{tag}.json").write_bytes(canonical(record))


def sweep(folder):
    for key in ("OPENBLAS_CORETYPE", "NPY_DISABLE_CPU_FEATURES"):
        require(key not in os.environ, "preexisting override")
    cmd = [sys.executable, "-sB", str(HERE / "dispatch.py"), str(folder)]
    baseline = json.loads(subprocess.check_output([*cmd, "detect"]))
    disable = ",".join(f for f in baseline["features"] if f in FLAGS)
    options = ["0" if baseline[k]["core"] == "Haswell" else "01" for k in ("numpy", "scipy")]
    options.append("01" if disable else "0")
    result = dict(records={}, grids={})
    for choice in itertools.product(*options):
        tag = "".join(choice)
        env = os.environ.copy()
        if choice[2] == "1":
            env["NPY_DISABLE_CPU_FEATURES"] = disable
        subprocess.run([*cmd, tag], env=env, check=True)
        row = json.loads((folder / f"{tag}.json").read_bytes())
        for pkg, limit in zip(("numpy", "scipy"), choice[:2], strict=True):
            expected = baseline[pkg].copy()
            if limit == "1":
                expected["core"] = "Haswell"
            require(row["info"][pkg] == expected, "library")
        features = baseline["features"] if choice[2] == "0" else ["X86_V3"]
        require(row["info"]["features"] == features, "features")
        for task in row["tasks"].values():
            grid = task.pop("values")
            require(result["grids"].setdefault(task["grid"], grid) == grid, "grid digest collision")
        print("DISPATCH", tag, row["info"], flush=True)
        result["records"][tag] = row
    raw = canonical(result)
    (folder / "dispatch.json").write_bytes(raw)
    print("LENSKDE_SHA256", sha(raw))
    packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    for i in range(0, len(packed), 900):
        print("LENSKDE_RECORDS", i // 900, packed[i : i + 900])


if __name__ == "__main__":
    output = Path(sys.argv[1])
    if len(sys.argv) == 2:
        sweep(output)
    else:
        run(output, sys.argv[2])
