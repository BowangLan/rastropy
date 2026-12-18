"""A public Fit.stat_profile over a tiled, precomputed ON/OFF response."""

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
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development275"))
from schedule import host, orders, require, sha  # noqa: E402

ARMS = ("stock", "control", "current", "direct")
SIZES = {"reference": 6, "medium": 8192, "large": 131072, "super": 1048576}
COUNT = 12


def inputs(n):
    import numpy as np

    sample = json.loads((HERE / "audit.json").read_bytes())["examples"]["6"]
    require(sample["anchor"] == 1 and sample["alpha"] == [1 / 12] * 6, "reference")
    cols = [np.resize(sample[k], n).reshape(n, 1, 1) for k in ("on", "off", "template", "mask")]
    return (*cols, np.linspace(1.01, 2.0, COUNT))


def setup(n):
    import numpy as np
    from gammapy.datasets import Datasets, SpectrumDatasetOnOff
    from gammapy.maps import MapAxis, RegionGeom, RegionNDMap
    from gammapy.modeling.models import PowerLawSpectralModel, ScaleSpectralModel, SkyModel

    on, off, template, mask, norms = inputs(n)
    axis = MapAxis.from_energy_bounds("1 TeV", "10 TeV", nbin=n, name="energy")
    geom = RegionGeom.create("icrs;circle(83.6,22.0,0.2)", axes=[axis])

    def cube(a):
        return RegionNDMap(geom, data=a)

    model = SkyModel(spectral_model=ScaleSpectralModel(PowerLawSpectralModel()), name="source")
    dataset = SpectrumDatasetOnOff(
        name="spectrum",
        models=model,
        counts=cube(on),
        counts_off=cube(off),
        mask_safe=cube(mask),
        acceptance=cube(np.ones_like(on)),
        acceptance_off=cube(np.full_like(on, 12.0)),
    )
    p = model.spectral_model.norm
    p.scan_values = norms
    ev = dataset.evaluators["source"]
    # Supply the fixed response explicitly. No energy redistribution matrix is built.
    ev.exposure = cube(np.ones_like(on))
    ev._cached_parameter_values_previous = np.array([1.0])
    ev._cached_parameter_values = np.array([1.0])
    ev._computation_cache = cube(template)
    vars(ev)["_compute_npred"] = ev._computation_cache
    return Datasets([dataset]), p, ev, norms


def direct(columns, norms):
    import numpy as np
    from gammapy.stats.fit_statistics import wstat

    on, off, template, mask, alpha = columns
    results = []
    for norm in norms:
        prediction = template * norm
        terms = wstat(on, off, alpha, prediction)
        results.append(np.sum(np.nan_to_num(terms)[mask]))
    return np.array(results), prediction


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(str((a.shape, a.dtype.str, a.strides)).encode())
        h.update(memoryview(a).cast("B"))
    return h.hexdigest()


def worker(arm):
    import gammapy
    import numpy as np
    from gammapy.modeling import Fit

    require((gammapy.__version__, np.__version__) == ("2.2", "2.5.5"), "profile")
    active = arm == "current"
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "build")
    native = sha(Path(_native.__file__)) if active else None
    original = Fit.stat_profile
    fit = Fit()
    for line in sys.stdin:
        tier, phase = line.split()
        ds, p, ev, norms = setup(SIZES[tier])
        template = ev._computation_cache
        cols = (
            ds[0].counts.data,
            ds[0].counts_off.data,
            template.data,
            ds[0].mask.data,
            ds[0].alpha.data,
        )
        before = digest(*cols, norms)
        trace = active and phase == "trace"
        gc.collect()
        with (
            warnings.catch_warnings(record=True) as seen,
            rt.capture_dispatch() if trace else nullcontext({}) as log,
        ):
            warnings.simplefilter("always")
            cpu, start = time.process_time_ns(), time.perf_counter_ns()
            with rt.accelerate_gammapy_fits() if active else nullcontext():
                if arm == "direct":
                    values, prediction = direct(cols, norms)
                else:
                    result = fit.stat_profile(ds, p)
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
        require(not seen, "warnings")
        if arm != "direct":
            values = result["stat_scan"]
            prediction = ev._compute_npred.data
            require(result["fit_results"] == [], "additional fits")
            require(np.array_equal(result["source.spectral.norm_scan"], norms), "norms")
            require(ev._computation_cache is template, "template")
            require(not np.shares_memory(prediction, template.data), "fresh map")
            require(ev._cached_parameter_values.tolist() == [norms[-1]], "last prediction")
            require(ev._cached_parameter_values_previous.tolist() == [1.0], "anchor")
        require(Fit.stat_profile is original and p.value == 1.0, "restore")
        require(("rastropy" in sys.modules) == active, "isolation")
        require(before == digest(*cols, norms), "mutation")
        require(values.shape == (COUNT,) and np.isfinite(values).all(), "profile")
        doc = dict(
            native=native,
            calls={"|".join(k): v for k, v in log.items()},
            output=digest(values, prediction),
            inputs=before,
            wall=wall,
            cpu=cpu,
            peak=resource.getrusage(0).ru_maxrss,
        )
        print(json.dumps(doc), flush=True)


def expected_calls(arm, i):
    if i == 0 and arm == "current":
        prefix = "gammapy.WStatFitStatistic.stat_sum_dataset|"
        return {prefix + "rust|profile": COUNT - 1, prefix + "gammapy|reference": 1}
    return {}


def run(path):
    processes = {}
    output = dict(
        host=host(),
        records={},
        sources={name: sha(HERE / name) for name in ("audit.json", "scaling.py", "SCALING.md")},
    )
    try:
        for arm in ARMS:
            processes[arm] = subprocess.Popen(
                [sys.executable, "-sB", str(Path(__file__).resolve()), "--worker", arm],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=dict(os.environ),
            )
        for tier in SIZES:
            rows = []
            for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
                row = {}
                for arm in order:
                    p = processes[arm]
                    p.stdin.write(tier + (" trace\n" if i == 0 else " time\n"))
                    p.stdin.flush()
                    row[arm] = json.loads(p.stdout.readline())
                    expected = expected_calls(arm, i)
                    require(row[arm]["calls"] == expected, "route")
                require(len({(v["inputs"], v["output"]) for v in row.values()}) == 1, "products")
                rows.append(dict(order=order, arms=row))
            output["records"][tier] = rows
            print(tier, "checked 12 rounds", flush=True)
        for p in processes.values():
            p.stdin.close()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in processes.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(output["host"] == host(), "host")
    with path.open("x") as stream:
        stream.write(json.dumps(output, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        run(Path(sys.argv[1]))
