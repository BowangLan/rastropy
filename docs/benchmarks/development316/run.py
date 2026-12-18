"""Matched Specutils guide and full-resolution solar trend measurements."""

import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import spectroscopy as s

HERE = Path(__file__).resolve().parent
# The locked spectroscopy environment also installs a top-level docs package.
sys.path.insert(0, str(HERE.parent / "development275"))
from schedule import ROOT, host, orders, require, sha  # noqa: E402

ARMS = ("stock", "control", "previous", "current")
SIZES = {"guide": 3827, **{t: s.SIZES[t] for t in ("medium", "large", "super")}}
BATCH = {"medium": 64, "large": 8, "super": 2}
FILES = [
    "build.rs",
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "rust/src/polynomial.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_polynomial.py",
    "src/rastropy/_table_scope.py",
    "benchmarks/spectroscopy.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development268/consumer/pyproject.toml",
    "docs/benchmarks/development268/consumer/uv.lock",
    ".github/workflows/continuum.yml",
    *("docs/benchmarks/development316/" + p for p in ("run.py", "measure.sh", "METHOD.md")),
]
VERSIONS = ("specutils", "astropy", "numpy", "scipy", "matplotlib", "pillow")
NAMES = ("polynomial Jacobian", "polynomial values", "polynomial basis")


def counts(tier, task, arm):
    if arm in ("stock", "control"):
        return {}
    n = repeats(tier, task)
    current = arm == "current"
    jac = 5 if task == "guide" else 0
    values = (32 if task == "guide" else n if task != "basis" else 0) if current else 0
    bases = n if current and task in ("fit", "basis") else 0
    return {
        "modeling.polynomial_fit|rust|" + key: value
        for key, value in zip(NAMES, (jac, values, bases))
        if value
    }


def repeats(tier, task):
    if task == "guide":
        return 1
    if task == "fit":
        return 8 if tier == "medium" else 1
    return BATCH[tier]


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def snapshot(value):
    import numpy as np

    if isinstance(value, np.ndarray):
        return [
            value.dtype.str,
            list(value.shape),
            list(value.strides),
            value.flags.num,
            digest(value),
        ]
    if isinstance(value, np.generic):
        return [value.dtype.str, digest(value)]
    if isinstance(value, dict):
        return {key: snapshot(v) for key, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [snapshot(v) for v in value]
    return value


def guide(folder):
    import specutils  # noqa: F401
    from astropy.config.paths import set_temp_cache
    from astropy.utils.data import import_file_to_cache

    units, code = s._statements(folder / "index.rst")
    source = folder / "spec.fits"
    s._verified(source, "SDSS", 604800, s.SDSS)
    cache = TemporaryDirectory()
    with set_temp_cache(cache.name):
        import_file_to_cache(s.URL, source)

    def evaluate():
        return s._guide(units, cache.name)

    return {"guide": evaluate}, lambda: dict(code=code, spectrum=sha(source), steps=len(units))


def solar(folder):
    import numpy as np
    from astropy.modeling import fitting, models

    x, y = (np.load(folder / f"{v}.npy") for v in ("x", "y"))
    x.flags.writeable = y.flags.writeable = False

    def fit():
        fitter = fitting.LinearLSQFitter()
        model = fitter(models.Chebyshev1D(3), x, y)
        residual = y - model(x)
        return model, residual, fitter.fit_info

    prepared = fit()[0]
    p = prepared.parameters

    def basis():
        return prepared.fit_deriv(x, *p)

    def values():
        return prepared(x)

    def inputs():
        return snapshot(dict(x=x, y=y, prepared=prepared.parameters, p=p))

    return dict(fit=fit, basis=basis, values=values), inputs


def observe(name, result):
    if name == "guide":
        require(len(result) == 12, "guide products")
        return {k: digest(v) for k, v in result.items()}
    if name == "fit":
        model, residual, info = result
        return snapshot(
            dict(
                params=model.parameters,
                domain=model.domain,
                window=model.window,
                residual=residual,
                solver=info,
            )
        )
    return snapshot([result, result.base])


def bindings():
    from astropy.modeling import fitting, models
    from astropy.modeling.fitting import _NonLinearLSQFitter

    return (
        models.Chebyshev1D.clenshaw,
        models.Chebyshev1D.fit_deriv,
        fitting.LinearLSQFitter.__call__,
        vars(_NonLinearLSQFitter)["_wrap_deriv"],
    )


def worker(folder, tier, arm):
    tasks, state = (guide if tier == "guide" else solar)(folder)
    before = state()
    original = bindings()
    require("rastropy" not in sys.modules, "startup")
    active = arm in ("previous", "current")
    binary = None
    if active:
        sys.path.insert(0, str(folder / "site"))
        import rastropy as rt
        from rastropy import _polynomial

        path = Path(rt._native.__file__).resolve()
        require(
            (folder / "site") in path.parents and rt._native.build_info()["profile"] == "release",
            "wheel",
        )
        require(
            sha(Path(_polynomial.__file__)) == sha(ROOT / "src/rastropy/_polynomial.py"), "code"
        )
        binary = sha(path)
    info = dict(
        arm=arm,
        pid=os.getpid(),
        cpu=host()["cpus"],
        binary=binary,
        versions={key: version(key) for key in VERSIONS},
        inputs=before,
    )
    print(json.dumps(info), flush=True)
    for line in sys.stdin:
        trace = int(line) == 0
        result = {}
        for key, fn in tasks.items():
            gc.collect()
            n = repeats(tier, key)
            with (
                warnings.catch_warnings(record=True) as seen,
                rt.capture_dispatch() if active and trace else nullcontext({}) as calls,
            ):
                warnings.simplefilter("always")
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                with (
                    rt.accelerate_polynomial_fits(models=arm == "current")
                    if active
                    else nullcontext()
                ) as scope:
                    for _ in range(n):
                        product = fn()
                wall = time.perf_counter_ns() - start
                cpu = time.process_time_ns() - cpu
            require(bindings() == original and (not active or scope.restored), "scope")
            require(("rastropy" in sys.modules) == active and state() == before, "inputs")
            result[key] = dict(
                wall=wall,
                cpu=cpu,
                n=n,
                peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                calls={"|".join(k): v for k, v in calls.items()},
                obs=dict(
                    output=observe(key, product),
                    warnings=[[w.category.__name__, str(w.message)] for w in seen],
                ),
            )
            del product
        print(json.dumps(result, allow_nan=False), flush=True)


def read(p):
    line = p.stdout.readline()
    require(line, "worker exited")
    return json.loads(line)


def sources():
    return {p: sha(ROOT / p) for p in FILES}


def run(folder, tier):
    if tier == "guide":
        data = {"spec.fits": s.SDSS, "index.rst": s.MANUAL}
    else:
        import numpy as np

        x, y, _ = s._solar(folder / "solar", tier)
        np.save(folder / "x.npy", x)
        np.save(folder / "y.npy", y)
        data = {"solar": s.ATLAS}
    doc = dict(
        tier=tier, host=host(), source=sources(), data=data, processes={}, rounds=[], complete=False
    )
    output = folder / "measurements.json"
    require(not output.exists(), "existing record")
    (wheel,) = (folder / "wheels").glob("*.whl")
    doc["wheel"] = sha(wheel)
    workers = {}

    def save():
        scratch = folder / "temp.json"
        scratch.write_text(json.dumps(doc, sort_keys=True, allow_nan=False) + "\n")
        scratch.replace(output)

    try:
        for arm in ARMS:
            workers[arm] = subprocess.Popen(
                [sys.executable, "-Bs", __file__, str(folder), tier, arm],
                stdout=subprocess.PIPE,
                stdin=subprocess.PIPE,
                text=True,
                cwd=ROOT,
            )
            proc = doc["processes"][arm] = read(workers[arm])
            save()
            for k in ("inputs", "cpu", "versions"):
                require(proc[k] == doc["processes"]["stock"][k], k)
        for i, order in enumerate([list(ARMS), *orders(ARMS, 8 if tier == "guide" else 3)]):
            group = dict(index=i, order=order, samples={})
            doc["rounds"].append(group)
            for arm in order:
                p = workers[arm]
                print(i, file=p.stdin, flush=True)
                values = group["samples"][arm] = read(p)
                for key, value in values.items():
                    ref = doc.setdefault("reference", {}).setdefault(key, value["obs"])
                    save()
                    require(ref == value["obs"], "observations")
                    require(value["calls"] == (counts(tier, key, arm) if not i else {}), "routes")
                    value["digest"] = hashlib.sha256(
                        json.dumps(value.pop("obs"), sort_keys=True).encode()
                    ).hexdigest()
            print(tier, i, order, flush=True)
    finally:
        for p in workers.values():
            p.stdin.close()
        codes = [p.wait() for p in workers.values()]
    require(
        codes == [0] * 4
        and all(sha(folder / k) == v for k, v in data.items())
        and doc["source"] == sources(),
        "clean exit",
    )
    doc["complete"] = True
    save()


if __name__ == "__main__":
    args = sys.argv[1:]
    (worker if len(args) == 3 else run)(Path(args[0]).resolve(), *args[1:])
