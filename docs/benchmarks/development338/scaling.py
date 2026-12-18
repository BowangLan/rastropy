"""Sweep the 27 original energy bins, keeping each response and background region."""

import contextlib
import hashlib
import itertools
import json
import os
import pickle
import platform
import resource
import subprocess
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from astropy.utils import data, iers
from gammapy.datasets import Datasets
from run import HERE, ROOT, matched, sources

from docs.benchmarks.development320.worker import check, statements

SIZES = (4, 16, 64)
ORDERS = ("ABC", *map("".join, itertools.permutations("ABC")))
CIRCLE = "gammapy.RegionGeom._init_copy|rust|CircleSkyRegion"
COMPOUND = "gammapy.RegionGeom._init_copy|rust|CompoundSkyRegion"


def load():
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    folder = Path(os.environ["GAMMAPY_DATA"])
    matched.download(folder)
    source = check(folder)
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    for code in statements(source)[:63]:
        exec(code, env)
    ds = env["datasets"]
    assert tuple(map(int, ds.names)) == (23523, 23526, 23559, 23592)
    return ds


def visit(rt, template, n, arm):
    ds = Datasets([template[i % 4].copy(name=f"obs{i}") for i in range(n)])
    edges = ds[0].counts.geom.axes["energy"].edges
    bins = list(zip(edges[:-1], edges[1:], strict=True))
    assert len(bins) == 27
    active = arm == "C"
    clocks = []
    h = hashlib.sha256()
    regions = hashlib.sha256()

    def stamp():
        return time.perf_counter_ns(), time.process_time_ns()

    def finish(start):
        clocks.append([x - y for x, y in zip(stamp(), start, strict=True)])

    def record(x):
        a = np.asarray(x)
        h.update(str((a.dtype.str, a.shape, a.strides, a.flags.num)).encode())
        h.update(a.tobytes())

    with warnings.catch_warnings(record=True) as log, rt.capture_dispatch() as calls:
        warnings.simplefilter("always")
        start = stamp()
        with rt.accelerate_gammapy_regions() if active else contextlib.nullcontext():
            finish(start)
            for i, (lo, hi) in enumerate(bins):
                start = stamp()
                out = ds.slice_by_energy(lo, hi)
                finish(start)
                assert len(out) == n and out.names == ds.names
                for obs, original in zip(out, ds, strict=True):
                    for name in (
                        "counts",
                        "counts_off",
                        "acceptance",
                        "acceptance_off",
                        "mask_safe",
                        "exposure",
                    ):
                        layer = getattr(obs, name)
                        record(layer.data)
                        h.update(str(layer.unit).encode())
                        if i in (0, 13, 26):
                            region = layer.geom.region
                            assert region is not getattr(original, name).geom.region
                            regions.update(pickle.dumps(region, protocol=5))
                    record(obs.edisp.edisp_map.data)
                    record(obs.counts.geom.axes["energy"].edges)
                    assert obs.counts.data.shape == (1, 1, 1)
                del out
            start = stamp()
        finish(start)
    observed = dict(
        data=h.hexdigest(),
        regions=regions.hexdigest(),
        warnings=[(w.category.__name__, str(w.message)) for w in log],
    )
    routes = {"|".join(key): v for key, v in calls.items()}
    if active:
        assert routes[CIRCLE] > 0 and routes[COMPOUND] > 0, routes
    else:
        assert not routes
    return dict(arm=arm, clocks=clocks, observed=observed, calls=routes)


def main(out, n):
    assert len(os.sched_getaffinity(0)) == 1 and n in SIZES
    folder = out / "scans"
    folder.mkdir()
    os.chdir(folder)
    template = load()
    site = out / "site"
    sys.path.insert(0, str(site))
    import rastropy as rt
    from rastropy import _native

    assert Path(rt.__file__).is_relative_to(site)
    packets = []
    for i, order in enumerate(ORDERS):
        records = [visit(rt, template, n, arm) for arm in order]
        if not i:
            ref = records[0]["observed"]
        assert all(r["observed"] == ref for r in records)
        packets.append(records)
        print(
            "round",
            i,
            [round(sum(pair[0] for pair in r["clocks"]) / 1e9, 3) for r in records],
            flush=True,
        )
    info = dict(
        n=n,
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        python=platform.python_version(),
        native=matched.sha(Path(_native.__file__)),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        job=os.environ.get("GITHUB_RUN_ID"),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        sources=sources()
        | {
            str(f.relative_to(ROOT)): matched.sha(f)
            for f in (
                HERE / "SCALING.md",
                HERE / "scaling.py",
                HERE / "scaling.sh",
                ROOT / ".github/workflows/crab-slices.yml",
            )
        },
    )
    (out / "measurements.json").write_text(
        json.dumps(dict(info=info, rounds=packets), sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
