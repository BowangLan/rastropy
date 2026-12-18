"""One unmodified tutorial in a new interpreter and empty working directory."""

import contextlib
import io
import json
import os
import resource
import sys
import time
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "development292"
sys.path.insert(0, str(PRIOR))

sys.path.insert(0, str(HERE.parents[2]))
from docs.benchmarks.development320.worker import (  # noqa: E402
    Capture,
    check,
    digest,
    products,
    seen,
    sha,
    statements,
)


def run(role, site):
    import copy

    from astropy.utils import data, iers
    from astropy.wcs import WCS

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    import astropy
    import gammapy
    import matplotlib.pyplot as plt
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.table import Table
    from astropy.time import Time
    from gammapy.datasets import Datasets
    from gammapy.estimators import parameter
    from gammapy.estimators.parameter import ParameterSensitivityEstimator as Est
    from gammapy.maps import RegionGeom, RegionNDMap
    from gammapy.modeling import Fit
    from gammapy.modeling.covariance import Covariance
    from gammapy.modeling.selection.nested import NestedModelSelection as Test
    from gammapy.stats.fit_statistics import WStatFitStatistic
    from pydantic import BaseModel

    assert role in ("stock", "control", "previous", "current")
    assert (astropy.__version__, gammapy.__version__, np.__version__) == ("7.2.4", "2.2", "2.5.5")
    assert plt.get_backend().lower() == "agg"
    assert len(os.sched_getaffinity(0)) == 1 and os.environ["PYTHONHASHSEED"] == "0"
    folder = Path(os.environ["GAMMAPY_DATA"])
    source = check(folder)
    items = statements(source)
    prepared = {}
    for code in items[1:16]:
        exec(code, prepared)
    active = role in ("previous", "current")
    bindings = (
        WCS.__deepcopy__,
        copy._deepcopy_dispatch.copy(),
        Est.parameter_matching_significance,
        parameter.find_roots,
        Est.run,
        Test.ts_asimov,
        Covariance.get_subcovariance,
        Covariance.set_subcovariance,
        Fit.run,
        Fit.optimize,
        Fit.confidence,
        Fit.stat_profile,
        vars(WStatFitStatistic)["stat_sum_dataset"],
        Datasets.models,
        Datasets.stat_sum,
        Datasets.slice_by_energy,
        vars(RegionGeom).get("_init_copy"),
        vars(RegionNDMap).get("_init_copy"),
    )
    assert "rastropy" not in sys.modules
    native = None
    if active:
        sys.path.insert(0, str(site))
        import rastropy as r
        import rastropy._gammapy_covariance
        import rastropy._gammapy_fits
        import rastropy._gammapy_maps
        import rastropy._gammapy_regions
        import rastropy._gammapy_sensitivity
        import rastropy._wcs_components

        assert Path(r.__file__).resolve().is_relative_to(site)
        native = sha(Path(r._native.__file__).read_bytes())
    roots = json.loads((PRIOR / "checkpoints.json").read_bytes())
    capture = Capture(Path.cwd(), np, u, Table, Time, SkyCoord, BaseModel)
    env = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    snapshots = {}
    times = []

    def stamp():
        return time.perf_counter_ns(), time.process_time_ns()

    def elapsed(then):
        return [a - b for a, b in zip(stamp(), then, strict=True)]

    # The same nested clock in every arm. Leave the solver and callbacks
    # untouched and exclude all observations from these intervals.
    original = Est.run
    searches = []
    slices = []
    select = Datasets.slice_by_energy

    def selection(*args, **kwargs):
        start = stamp()
        data = select(*args, **kwargs)
        slices.append(elapsed(start))
        return data

    def measured(self, datasets):
        start = stamp()
        value = original(self, datasets)
        searches.append(elapsed(start))
        return value

    from unittest.mock import patch

    with (
        patch.object(Est, "run", measured),
        patch.object(Datasets, "slice_by_energy", selection),
        warnings.catch_warnings(record=True) as log,
        r.capture_dispatch() if active else contextlib.nullcontext() as audit,
    ):
        start = stamp()
        with (
            r.accelerate_gammapy_sensitivity(batch=True) if active else contextlib.nullcontext(),
            r.accelerate_gammapy_covariance(shared_model=True)
            if active
            else contextlib.nullcontext(),
            r.accelerate_gammapy_fits(flux_points=True, joint=True, batch=True)
            if active
            else contextlib.nullcontext(),
            r.accelerate_gammapy_regions(maps=role == "current")
            if active
            else contextlib.nullcontext(),
            r.accelerate_wcs_copies() if active else contextlib.nullcontext(),
        ):
            times.append(elapsed(start))
            for i, code in enumerate(items):
                start = stamp()
                exec(code, env)
                times.append(elapsed(start))
                if str(i) in roots:
                    snap = capture.snapshot(env, i, roots[str(i)], final=i == 106)
                    snapshots[str(i)] = digest(
                        [snap["selected"], snap["selected_object_identity_aliases"]]
                    )
            start = stamp()
        times.append(elapsed(start))
        plots = []
        for f in plt.get_fignums():
            output = io.BytesIO()
            plt.figure(f).savefig(output, format="png", dpi=100)
            plots.append(sha(output.getvalue()))
    assert bindings == (
        WCS.__deepcopy__,
        copy._deepcopy_dispatch.copy(),
        Est.parameter_matching_significance,
        parameter.find_roots,
        Est.run,
        Test.ts_asimov,
        Covariance.get_subcovariance,
        Covariance.set_subcovariance,
        Fit.run,
        Fit.optimize,
        Fit.confidence,
        Fit.stat_profile,
        vars(WStatFitStatistic)["stat_sum_dataset"],
        Datasets.models,
        Datasets.stat_sum,
        Datasets.slice_by_energy,
        vars(RegionGeom).get("_init_copy"),
        vars(RegionNDMap).get("_init_copy"),
    )
    assert active == ("rastropy" in sys.modules)
    assert len(snapshots) == 19 and len(plots) == 8
    assert env["obs_ids"] == [23523, 23526, 23559, 23592]
    assert env["result_joint"].success and env["result_stacked"].success
    fits = [float(env[k].total_stat) for k in ("result_joint", "result_stacked")]
    files = {str(p): p.read_bytes() for p in Path("spectrum_analysis").iterdir()}
    cleaned, _ = products(files)
    check(folder)
    results = dict(
        fits=fits,
        plots=plots,
        snapshots=snapshots,
        warnings=seen(log),
        products={k: sha(repr(v).encode()) for k, v in cleaned.items()},
    )
    assert len(slices) == 41
    assert len(times) == 109 and len(searches) == 41
    report = dict(
        role=role,
        native=native,
        times=times,
        searches=searches,
        slices=slices,
        observed=results,
        raw_files={k: sha(v) for k, v in files.items()},
        calls={"|".join(k): n for k, n in (audit or {}).items()},
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )

    # Separate capacity check. Never charge these calls to the tutorial.
    import gc

    systems = [d.counts.slice_by_idx({"energy": slice(0, 1)}) for d in env["datasets"]]
    assert len(systems) == 4
    for m in systems:
        m.geom.wcs.pixel_to_world(0, 0)

    def observe(m):
        g = m.geom
        return [
            g.wcs.to_header_string(),
            g.wcs.all_pix2world([[0, 0], [2, 2]], 0).tobytes().hex(),
            g.axes[0]._nodes.tobytes().hex(),
            float(g.region.center.data.lon.rad).hex(),
            float(g.region.center.data.lat.rad).hex(),
            float(g.region.radius.rad).hex(),
            str(m.unit),
            str(m.data.dtype),
            m.data.shape,
            m.data.tobytes().hex(),
        ]

    original = [observe(m.copy()) for m in systems]
    report["copies"] = {}
    for count in (256, 2048, 16384):
        gc.collect()
        with r.capture_dispatch() if active else contextlib.nullcontext() as trace:
            start = stamp()
            with (
                r.accelerate_gammapy_regions(maps=role == "current")
                if active
                else contextlib.nullcontext(),
                r.accelerate_wcs_copies() if active else contextlib.nullcontext(),
            ):
                for _ in range(count // 4):
                    copied = [m.copy() for m in systems]
            duration = elapsed(start)
        assert original == [observe(m) for m in copied]
        for src, dst in zip(systems, copied, strict=True):
            assert src.geom.wcs.wcs is not dst.geom.wcs.wcs
            assert src.geom.region is not dst.geom.region
            assert not np.shares_memory(src.geom.axes[0]._nodes, dst.geom.axes[0]._nodes)
            assert not np.shares_memory(src.data, dst.data)
            dst.geom.wcs.wcs.crpix[0] += 1
            dst.geom.axes[0]._nodes[0] *= 0.5
            dst.data[...] = 1
        assert original == [observe(m.copy()) for m in systems]
        report["copies"][str(count)] = dict(
            times=duration,
            hits=(trace or {}).get(("gammapy.RegionNDMap._init_copy", "rust", "geometry"), 0),
            digest=digest([original, [observe(m) for m in copied]]),
        )
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report = run(sys.argv[1], Path(sys.argv[2]).resolve())
    Path("result.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")
