"""Run the intact SunPy gallery on its registered local AIA sample."""

import argparse
import ast
import gc
import hashlib
import itertools
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import erfa
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import reproject
import scipy
import sunpy
import sunpy.map
from astropy import units as u
from astropy.coordinates import (
    Angle,
    CartesianRepresentation,
    SphericalRepresentation,
    UnitSphericalRepresentation,
    frame_transform_graph,
)
from astropy.utils import data, iers
from astropy.wcs import utils as wcs_utils
from astropy.wcs.wcsapi import fitswcs
from sunpy.coordinates import Helioprojective, _transformations
from sunpy.coordinates.utils import get_heliocentric_angle
from sunpy.util import decorators

FITS = "49bda3ad85bb83825d76b0cccc6a3aae5662d9106a208d0f9d7ceb9c97e3abe4"
SOURCE = "98dbefe0f388739236f2321d6fc736b57d27209f869005fd27fa904aff5ed208"
SAMPLE = Path(sunpy.config.get("downloads", "sample_dir")) / "AIA20110607_063302_0171_lowres.fits"
MAPS = ("aiamap", "out_warp", "out_warp_with_screen")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def contexts():
    return [
        _transformations._ignore_sun_motion.get(),
        _transformations._autoapply_diffrot.get(),
        Helioprojective._assumed_screen.get(),
        list(decorators._active_contexts.get()),
    ]


def bindings():
    return (
        tuple(
            (vars(t)["to_cartesian"], vars(t)["from_cartesian"])
            for t in (SphericalRepresentation, UnitSphericalRepresentation)
        ),
        Angle._wrap_at,
        CartesianRepresentation.transform,
        CartesianRepresentation.norm,
        CartesianRepresentation.dot,
        CartesianRepresentation.cross,
        tuple(
            (s, t, v)
            for s, row in vars(frame_transform_graph)["_graph"].items()
            for t, v in row.items()
        ),
        tuple(map(tuple, wcs_utils.WCS_FRAME_MAPPINGS)),
        tuple(map(tuple, wcs_utils.FRAME_WCS_MAPPINGS)),
        tuple(tuple(row.items()) for row in fitswcs.CTYPE_TO_UCD1_CUSTOM),
    )


def klass(x):
    return type(x).__module__ + "." + type(x).__qualname__


def arr(a):
    view = np.asarray(a)
    key = sha(view.tobytes())
    return dict(
        shape=list(view.shape),
        dtype=view.dtype.str,
        strides=list(view.strides),
        flags=view.flags.num,
        cls=klass(a),
        base=klass(a.base),
        sha256=key,
    )


def metadata(mapping):
    return [[str(k), klass(v), str(v)] for k, v in mapping.items()]


def snapshot(env):
    maps = {}
    for key in MAPS:
        m = env[key]
        a = m.data
        assert a.shape == (1024, 1024) and a.dtype.kind == "f"
        maps[key] = dict(
            data=arr(a),
            cls=klass(m),
            meta=metadata(m.meta),
            mask=None if m.mask is None else arr(m.mask),
            unit=str(m.unit),
            nan=int(np.isnan(a).sum()),
            uncertainty=klass(m.uncertainty),
        )
    assert not any(
        np.shares_memory(env[i].data, env[j].data) for i, j in itertools.combinations(MAPS, 2)
    )
    figures = []
    for n in plt.get_fignums():
        fig = plt.figure(n)
        figures.append(
            dict(
                rgba=arr(np.asarray(fig.canvas.buffer_rgba())),
                axes=[
                    dict(
                        cls=klass(ax),
                        title=ax.get_title(),
                        x=list(ax.get_xlim()),
                        y=list(ax.get_ylim()),
                    )
                    for ax in fig.axes
                ],
            )
        )
    assert len(figures) == 2 and [len(fig["axes"]) for fig in figures] == [1, 4]
    times = {}
    for key in ("in_time", "out_time"):
        t = env[key]
        times[key] = [float(t.jd1).hex(), float(t.jd2).hex(), t.scale, t.format, t.precision]
    return dict(
        maps=maps,
        figures=figures,
        times=times,
        header=metadata(env["header"]),
        wcs=env["out_wcs"].to_header().tostring(),
        center=str(env["out_center"]),
        frame=str(env["out_frame"]),
        names=sorted(env),
    )


def disk_grid(smap, scale):
    """Mean finite cosines and sampling coverage within each observed pixel."""
    ny, nx = smap.data.shape
    size = nx * scale
    rows = min(ny, 2**20 // (size * scale))
    image = np.empty((ny, nx), dtype=np.float64)
    samples = np.empty((ny, nx), dtype=np.uint8)
    x = (np.arange(size) + 0.5) / scale - 0.5
    for start in range(0, ny, rows):
        stop = min(start + rows, ny)
        y = (np.arange(start * scale, stop * scale) + 0.5) / scale - 0.5
        xx, yy = np.meshgrid(x, y)
        sky = smap.pixel_to_world(xx * u.pix, yy * u.pix)
        angle = get_heliocentric_angle(sky)
        mu = np.cos(angle).to_value(u.one).reshape(stop - start, scale, nx, scale)
        valid = np.isfinite(mu)
        total = np.sum(mu, where=valid, axis=(1, 3))
        count = valid.sum(axis=(1, 3))
        samples[start:stop] = count
        block = image[start:stop]
        block.fill(np.nan)
        np.divide(total, count, out=block, where=count != 0)
    return image, samples


def execute(name, arm, gate, units, smap):
    assert not plt.get_fignums()
    gc.collect()
    original = bindings()
    before = contexts()
    steps, env = [], {}
    if arm in ("previous", "serial", "current"):
        import rastropy

        kwargs = {} if arm == "previous" else {"workers": 1 if arm == "serial" else 4}
        factory = rastropy.accelerate_geometry
        tracing = rastropy.capture_dispatch() if gate else nullcontext()
    else:
        factory, kwargs, tracing = nullcontext, {}, nullcontext()
    with warnings.catch_warnings(record=True) as caught, tracing as trace:
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with factory(**kwargs):
            if name == "gallery":
                for i, code in enumerate(units, 1):
                    prefix = len(caught)
                    exec(code, env)
                    if gate:
                        assert contexts() == before
                        steps.append(
                            [
                                i,
                                sorted(env),
                                len(caught) - prefix,
                                {k: sha(env[k].data.tobytes()) for k in MAPS if k in env},
                            ]
                        )
                for num in plt.get_fignums():
                    plt.figure(num).canvas.draw()
            else:
                scale = {"medium": 1, "large": 2, "super": 4}[name]
                image, coverage = disk_grid(smap, scale)
        wall = time.perf_counter_ns() - start
        used = time.process_time_ns() - cpu
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if name == "gallery":
            observed = snapshot(env)
            assert Path(env["AIA_171_IMAGE"]) == SAMPLE
            values = [observed["maps"][k]["data"]["sha256"] for k in MAPS]
            values.extend(f["rgba"]["sha256"] for f in observed["figures"])
            counts = [observed["maps"][k]["nan"] for k in MAPS]
        else:
            assert not np.shares_memory(image, smap.data)
            assert image.shape == coverage.shape == smap.data.shape
            assert np.array_equal(coverage == 0, np.isnan(image))
            assert np.nanmax(image) <= 1 and np.nanmin(image) >= 0
            assert 0 < coverage.sum() <= image.size * scale**2
            observed = dict(image=arr(image), coverage=arr(coverage), input=arr(smap.data))
            values = [observed[key]["sha256"] for key in ("image", "coverage", "input")]
            counts = [int(coverage.sum()), int(np.sum(coverage > 0))]
    observed["warnings"] = [[klass(w.message), str(w.message)] for w in caught]
    assert original == bindings() and contexts() == before
    plt.close("all")
    return dict(
        wall_ns=wall,
        cpu_ns=used,
        peak_kib=rss,
        arrays=values,
        counts=counts,
        output=sha(json.dumps(observed, sort_keys=True).encode()),
        warnings=observed["warnings"],
        checkpoints=steps,
        calls=[[*k, v] for k, v in sorted(trace.items())] if trace is not None else [],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("arm", choices=["stock", "control", "previous", "serial", "current"])
    parser.add_argument("cases", nargs="+", choices=["gallery", "medium", "large", "super"])
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("requires assertions")
    iers.conf.auto_download = False
    data.conf.allow_internet = False
    assert matplotlib.get_backend().lower() == "agg"
    source = args.source.read_bytes()
    assert sha(source) == SOURCE and sha(SAMPLE.read_bytes()) == FITS
    units = [
        compile(ast.Module([node], []), "<sunpy-gallery>", "exec")
        for node in ast.parse(source).body
    ]
    assert len(units) == 28 and "rastropy" not in sys.modules
    native = wrapper = None
    if args.arm not in ("stock", "control"):
        import rastropy
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
        native = sha(Path(_native.__file__).read_bytes())
        wrapper = sha(Path(rastropy.__file__).with_name("_geometry.py").read_bytes())
    smap = None
    preparation = []
    series = {}
    for name in args.cases:
        if name != "gallery" and smap is None:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                smap = sunpy.map.Map(SAMPLE)
            preparation = [[klass(w.message), str(w.message)] for w in caught]
        row = execute(name, args.arm, args.gate, units, smap)
        print(args.arm, name, round(row["wall_ns"] / 1e9, 4), row["output"][:10], flush=True)
        series[name] = row
    assert sha(SAMPLE.read_bytes()) == FITS and sha(args.source.read_bytes()) == SOURCE
    if native is None:
        assert "rastropy" not in sys.modules
    record = dict(
        preparation=preparation,
        sample=FITS,
        source=SOURCE,
        cases=args.cases,
        native=native,
        wrapper=wrapper,
        arm=args.arm,
        gate=args.gate,
        cpus=sorted(os.sched_getaffinity(0)),
        series=series,
        versions={
            m.__name__: m.__version__
            for m in (astropy, sunpy, erfa, matplotlib, np, scipy, reproject)
        },
    )
    with args.dest.open("x") as destination:
        json.dump(record, destination, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    main()
