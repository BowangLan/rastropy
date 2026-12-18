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

ARMS = ("stock", "control", "previous", "current")
SIZES = {"four": (4, 6), "medium": (16, 512), "large": (64, 2048), "super": (256, 4096)}
LOOKUPS = 128
COUNT = 12


def inputs(n):
    import numpy as np

    sample = json.loads((HERE.parent / "development317/audit.json").read_bytes())["examples"]["6"]
    require(sample["anchor"] == 1 and sample["alpha"] == [1 / 12] * 6, "reference")
    cols = [np.resize(sample[k], n).reshape(n, 1, 1) for k in ("on", "off", "template", "mask")]
    return (*cols, np.linspace(1.01, 2.0, COUNT))


def setup(count, n):
    import numpy as np
    from gammapy.datasets import Datasets, SpectrumDatasetOnOff
    from gammapy.maps import MapAxis, RegionGeom, RegionNDMap
    from gammapy.modeling import Parameters
    from gammapy.modeling.covariance import Covariance
    from gammapy.modeling.models import PowerLawSpectralModel, ScaleSpectralModel, SkyModel

    on, off, template, mask, norms = inputs(n)
    axis = MapAxis.from_energy_bounds("1 TeV", "10 TeV", nbin=n, name="energy")
    geom = RegionGeom.create("icrs;circle(83.6,22.0,0.2)", axes=[axis])

    def cube(a):
        return RegionNDMap(geom, data=a)

    model = SkyModel(spectral_model=ScaleSpectralModel(PowerLawSpectralModel()), name="source")
    spectra, evaluators = [], []
    p = model.spectral_model.norm
    p.scan_values = norms
    p.error = 0.3
    for i in range(count):
        dataset = SpectrumDatasetOnOff(
            name=f"spectrum-{i}",
            models=model,
            counts=cube(on.copy()),
            counts_off=cube(off.copy()),
            mask_safe=cube(mask.copy()),
            acceptance=cube(np.ones_like(on)),
            acceptance_off=cube(np.full_like(on, 12.0)),
        )
        ev = dataset.evaluators["source"]
        # Supply the fixed response explicitly. No energy redistribution matrix is built.
        ev.exposure = cube(np.ones_like(on))
        ev._cached_parameter_values_previous = np.array([1.0])
        ev._cached_parameter_values = np.array([1.0])
        ev._computation_cache = cube(template.copy())
        vars(ev)["_compute_npred"] = ev._computation_cache
        spectra.append(dataset)
        evaluators.append(ev)
    ds = Datasets(spectra)
    ds._covariance = Covariance(Parameters([p]), data=[[0.09]])
    ds.models
    return ds, p, evaluators, norms


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(str((a.shape, a.dtype.str, a.strides)).encode())
        h.update(memoryview(a).cast("B"))
    return h.hexdigest()


def worker(arm):
    import astropy
    import gammapy
    import numpy as np
    from gammapy.datasets import Datasets
    from gammapy.modeling import Fit

    require(
        (astropy.__version__, gammapy.__version__, np.__version__) == ("7.2.4", "2.2", "2.5.5"),
        "versions",
    )
    active = arm in {"current", "previous"}
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "build")
    binary = sha(Path(_native.__file__)) if active else None
    original = Fit.stat_profile, Datasets.models
    fit = Fit()
    for line in sys.stdin:
        tier, phase = line.split()
        count, bins = SIZES[tier]
        ds, p, evs, norms = setup(count, bins)
        templates = [ev._computation_cache for ev in evs]
        sky = ds[0].models[0]
        columns = [
            x
            for d, t in zip(ds, templates, strict=True)
            for x in (
                d.counts.data,
                d.counts_off.data,
                d.acceptance.data,
                d.acceptance_off.data,
                d.mask_safe.data,
                t.data,
            )
        ]
        before = digest(*columns, norms)
        trace = active and phase == "trace"

        def blocks():
            if active:
                return rt.accelerate_gammapy_covariance(shared_model=arm == "current")
            return nullcontext()

        gc.collect()
        with (
            warnings.catch_warnings(record=True) as seen,
            rt.capture_dispatch() if trace else nullcontext({}) as log,
        ):
            warnings.simplefilter("always")
            cpu, start = time.process_time_ns(), time.perf_counter_ns()
            with blocks():
                collected = [ds.models for _ in range(LOOKUPS)]
            lookup = time.perf_counter_ns() - start
            lookup_cpu = time.process_time_ns() - cpu
            require(len({id(m) for m in collected}) == LOOKUPS, "fresh model containers")
            require(
                all(
                    m[0] is sky
                    and m._covariance.data is ds._covariance.data
                    and m._covariance.parameters[0] is p
                    for m in collected
                ),
                "model aliases",
            )
            variances = [m._covariance._variance for m in collected]
            del collected
            gc.collect()
            cpu, start = time.process_time_ns(), time.perf_counter_ns()
            with blocks(), rt.accelerate_gammapy_fits() if active else nullcontext():
                result = fit.stat_profile(ds, p)
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
        require(not seen and ("rastropy" in sys.modules) == active, "warnings and imports")
        require(original == (Fit.stat_profile, Datasets.models) and p.value == 1.0, "restore")
        values = result["stat_scan"]
        require(
            result["fit_results"] == []
            and np.array_equal(result["source.spectral.norm_scan"], norms),
            "fit",
        )
        require(values.shape == (COUNT,) and np.isfinite(values).all(), "profile")
        predictions = []
        for ev, template in zip(evs, templates, strict=True):
            require(ev._computation_cache is template, "template")
            prediction = ev._compute_npred.data
            require(not np.shares_memory(prediction, template.data), "fresh map")
            require(ev._cached_parameter_values.tolist() == [norms[-1]], "last prediction")
            require(ev._cached_parameter_values_previous.tolist() == [1.0], "anchor")
            predictions.append(prediction)
        require(before == digest(*columns, norms), "mutation")
        output = digest(
            values,
            *predictions,
            *variances,
            ds._covariance.data,
            sky._covariance.data,
            sky.spectral_model._covariance.data,
            np.array([p.error, p.factor, p.value]),
        )
        print(
            json.dumps(
                dict(
                    native=binary,
                    inputs=before,
                    output=output,
                    calls={"|".join(k): v for k, v in log.items()},
                    wall=wall,
                    cpu=cpu,
                    lookup=lookup,
                    lookup_cpu=lookup_cpu,
                    peak=resource.getrusage(0).ru_maxrss,
                )
            ),
            flush=True,
        )
        del ds, evs, columns, templates, predictions, sky, result


def routes(arm, i, tier, calls):
    if i or arm in ("stock", "control"):
        require(not calls, "unexpected audit")
        return
    count = SIZES[tier][0]
    prefix = "gammapy.WStatFitStatistic.stat_sum_dataset|"
    require(
        calls[prefix + "gammapy|reference"] == count
        and calls[prefix + "rust|profile"] == (COUNT - 1) * count,
        "fit calls",
    )
    shared = calls.get("gammapy.Datasets.models|rust|shared variance", 0)
    require(shared == LOOKUPS + 39 if arm == "current" else shared == 0, "shared model lookups")


def run(path):
    processes = {}
    output = dict(
        host=host(),
        records={},
        sources={
            name: sha(HERE / name)
            for name in ("scaling.py", "SCALING.md", "../development317/audit.json")
        },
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
                    routes(arm, i, tier, row[arm]["calls"])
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
