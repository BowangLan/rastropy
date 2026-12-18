"""A sky catalog on Astropy WCSAxes, measured from Table input to PNG."""

import gc
import hashlib
import io
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.table import Table
from astropy.visualization.wcsaxes import WCSAxes
from astropy.wcs import WCS
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.transforms import Bbox, BboxBase

from docs.benchmarks.development275.schedule import require, sha


def draw(path, n):
    # Read only the columns used to construct the ICRS overlay.
    with pq.ParquetFile(path) as file:
        batch = next(
            file.iter_batches(
                batch_size=899259, columns=["objectid", "objra", "objdec"], use_threads=False
            )
        )
    t = Table(
        [c.to_numpy(zero_copy_only=True) for c in batch.columns],
        names=("id", "ra", "dec"),
        copy=False,
    )
    require(len(t) == 899259, "full tile")
    if n < len(t):
        t = t[np.linspace(0, len(t) - 1, n, dtype=np.intp)]
    sky = SkyCoord(t["ra"], t["dec"], unit=u.deg)
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.cdelt = [-0.01, 0.01]
    w.wcs.crval = [17.0, -28.0]
    w.wcs.crpix = [600.5, 400.5]
    fig = Figure(figsize=(9, 6), dpi=110)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(projection=w)
    ax.set(xlim=(0, 1200), ylim=(0, 800))
    ax.coords[0].set_major_formatter("d.dd")
    ax.coords[1].set_major_formatter("d.dd")
    ax.set_xlabel("Right ascension")
    ax.set_ylabel("Declination")
    ax.set_title("ZTF DR24   ·   ICRS positions")
    cloud = ax.scatter_coord(
        sky, s=0.35, marker=".", color="#31578e", linewidth=0, alpha=0.42, label=f"{n:,} sources"
    )
    key = ax.legend(loc="best", markerscale=12)
    stream = io.BytesIO()
    canvas.print_png(stream)
    return t, sky, ax, cloud, canvas, key, stream


def tick():
    return time.perf_counter_ns(), time.process_time_ns()


def stop(start):
    wall, cpu = tick()
    return dict(wall=wall - start[0], cpu=cpu - start[1])


def run(path, n, arm, save):
    require(arm in ("stock", "control", "current") and "rastropy" not in sys.modules, "role")
    current = arm == "current"
    binary = None
    context = nullcontext
    audit = nullcontext({})
    if current:
        import rastropy
        from rastropy import _native

        binary = sha(Path(_native.__file__))
        import rastropy._plot_legends  # load modules outside the job clock

        require(_native.build_info()["profile"] == "release", "release")
        context = rastropy.accelerate_plot_legends
        if save:
            audit = rastropy.capture_dispatch()
    originals = (BboxBase.count_contains, Legend._auto_legend_data, Legend._find_best_position)
    gc.collect()
    gc.disable()
    with warnings.catch_warnings(record=True) as log, audit as events:
        warnings.simplefilter("always")
        start = tick()
        with context():
            t, sky, ax, cloud, canvas, key, stream = draw(path, n)
        clocks = {"job": stop(start)}
        require(isinstance(ax, WCSAxes) and len(sky) == n, "sky")
        draw_calls = dict(events)
        renderer = canvas.get_renderer()
        start = tick()
        with context():
            box = key.get_window_extent(renderer)
        clocks["legend"] = stop(start)
        layout_calls = dict(events)
        # Fresh display coordinates. Exclude their preparation from this separate
        # lower-level count. Use ten overlapping viewport boxes on the same sky.
        _, transform, points, _ = cloud._prepare_points()
        xy = np.ascontiguousarray(transform.transform(points))
        require(xy.shape == (n, 2) and xy.dtype == np.dtype("f8"), "coordinates")
        boxes = [Bbox.from_bounds(110 + 60 * i, 80 + 30 * i, 230, 164) for i in range(10)]
        times = max(1, 524288 // n)
        with context():
            start = tick()
            counts = [[b.count_contains(xy) for b in boxes] for _ in range(times)]
            clocks["count"] = dict(stop(start), batch=times)
        require(all(c == counts[0] for c in counts) and sum(counts[0]) > 0, "point counts")
        require(all(type(v) is np.intp for v in counts[0]), "return type")
    require(
        originals
        == (BboxBase.count_contains, Legend._auto_legend_data, Legend._find_best_position),
        "bindings",
    )
    require(current == ("rastropy" in sys.modules), "stock isolation")
    gc.enable()

    def digest(b):
        return hashlib.sha256(b).hexdigest()

    state = dict(
        png=digest(stream.getbuffer()),
        image=digest(canvas.buffer_rgba()),
        view=box.extents.tolist(),
        data=ax.dataLim.extents.tolist(),
        shape=xy.shape,
        source=digest(t.as_array().tobytes()),
        display=digest(xy.tobytes()),
        mask=digest(np.ma.getmaskarray(cloud.get_offsets()).tobytes()),
        counts=[int(v) for v in counts[0]],
        stale=[bool(key.stale), bool(ax.stale)],
        warnings=[[r.category.__name__, str(r.message)] for r in log],
    )
    if save:
        Path(save).write_bytes(stream.getbuffer())
    return dict(
        arm=arm,
        cpus=sorted(os.sched_getaffinity(0)),
        binary=binary,
        versions={name: version(name) for name in ("numpy", "astropy", "matplotlib", "pyarrow")},
        clocks=clocks,
        state=state,
        calls=[{"|".join(k): v for k, v in e.items()} for e in (draw_calls, layout_calls, events)],
        restored=True,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            run(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]),
            allow_nan=False,
            sort_keys=True,
        )
    )
