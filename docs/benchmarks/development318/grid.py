"""Fixed-size coordinate batches from the IRSA 350 micron map, on one CPU."""

import gc
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from overlay import HERE, OP, ROOT, encode, replay, require, schedule, sha

ARMS = ("stock", "control", "current", "bulk")
SHAPES = {
    "markers": (512, 2),
    "spines": (48000, 1000),
    "medium": (65536, 4096),
    "large": (1048576, 4096),
    "super": (5153387, 4096),
}
INPUT = replay.SOURCES["hhli.fits"]


def make_grid(folder):
    import numpy as np
    from astropy.io import fits
    from astropy.wcs import WCS
    from astropy.wcs.utils import wcs_to_celestial_frame

    path = folder / "hhli.fits"
    require(sha(path) == INPUT, "map")
    with fits.open(path) as hdus:
        hdu = hdus["image"]
        wcs = WCS(hdu).celestial
        frame = wcs_to_celestial_frame(wcs)
        require(hdu.shape == (2141, 2407) and frame.name == "fk5", "image")
        require((frame.equinox.jd1, frame.equinox.jd2) == (2451545.0, 0.0), "equinox")
        xy = np.empty((5153387, 2))
        for start in range(0, len(xy), 65536):
            block = xy[start : start + 65536]
            y, x = np.divmod(np.arange(start, start + len(block)), 2407)
            block[:, 0], block[:, 1] = wcs.pixel_to_world_values(x, y)
    require(np.isfinite(xy).all(), "sky coverage")
    np.save(folder / "sky.npy", xy, allow_pickle=False)


def dispatch(size, arm, warm):
    if not warm or arm != "current":
        return {}
    n, batch = SHAPES[size]
    return {OP + "|astropy|first": 1, OP + "|rust|rotation": (n - 1) // batch}


def worker(folder, arm):
    import astropy
    import erfa
    import numpy as np
    from astropy import units as u
    from astropy.io import fits
    from astropy.visualization.wcsaxes.transforms import CoordinateTransform
    from astropy.wcs import WCS
    from astropy.wcs.utils import wcs_to_celestial_frame

    require(
        (astropy.__version__, np.__version__, erfa.__version__) == ("7.2.4", "2.5.5", "2.0.1.5"),
        "profile",
    )
    active = arm == "current"
    if active:
        sys.path.insert(0, str(folder / "site"))
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release")
    binary = sha(Path(_native.__file__)) if active else None
    original = CoordinateTransform.transform
    header = fits.getheader(folder / "hhli.fits", extname="image")
    source = wcs_to_celestial_frame(WCS(header).celestial)
    mixed = CoordinateTransform(source, [u.deg] * 2, "galactic", [u.deg] * 2)
    sky = np.load(folder / "sky.npy", mmap_mode="r", allow_pickle=False).view(np.ndarray)
    require(not sky.flags.writeable and sky.shape == (5153387, 2), "protected coordinates")
    for line in sys.stdin:
        size, phase = line.split()
        n, step = SHAPES[size]
        xy = sky[:n]
        if arm == "bulk":
            step = n
        batches = [xy[i : i + step] for i in range(0, n, step)]
        gc.collect()
        with (
            rt.capture_dispatch() if active and phase == "trace" else nullcontext({}) as log,
            warnings.catch_warnings(record=True) as seen,
        ):
            warnings.simplefilter("always")
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            with rt.accelerate_wcs_overlays() if active else nullcontext():
                if arm == "bulk":
                    output = mixed.transform(xy)
                else:
                    output = np.concatenate([mixed.transform(x) for x in batches])
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
        require(not seen and ("rastropy" in sys.modules) == active, "warnings and isolation")
        require(
            CoordinateTransform.transform is CoordinateTransform.transform_non_affine is original,
            "restored",
        )
        require(
            type(output) is np.ndarray and output.flags.owndata and output.flags.writeable, "owned"
        )
        require(
            output.shape == (n, 2) and output.dtype == np.float64 and output.strides == (16, 8),
            "format",
        )
        require(np.isfinite(output).all() and not np.shares_memory(output, xy), "values")
        import hashlib

        row = dict(
            wall=wall,
            cpu=cpu,
            peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            binary=binary,
            calls={"|".join(k): v for k, v in log.items()},
            inputs=hashlib.sha256(xy).hexdigest(),
            output=hashlib.sha256(output).hexdigest(),
        )
        del output
        print(encode(row).decode(), flush=True)


def run(folder):
    import json

    make_grid(folder)
    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    doc = dict(
        host=schedule.host(),
        input=INPUT,
        grid=sha(folder / "sky.npy"),
        native=sha(binary),
        sources={f: sha(HERE / f) for f in ("overlay.py", "grid.py", "GRID.md", "grid.sh")},
        rounds={},
        complete=False,
    )
    target = folder / "run.json"
    require(not target.exists(), "fresh output")
    processes = {}
    try:
        for arm in ARMS:
            processes[arm] = subprocess.Popen(
                [sys.executable, "-sB", str(HERE / "grid.py"), str(folder), arm],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=ROOT,
                env=dict(os.environ, PYTHONPATH=str(ROOT)),
            )
        for size in SHAPES:
            visits = doc["rounds"][size] = []
            for i, order in enumerate([list(ARMS), *schedule.orders(ARMS, 3)]):
                samples = {}
                for arm in order:
                    p = processes[arm]
                    p.stdin.write(size + (" trace\n" if not i else " timed\n"))
                    p.stdin.flush()
                    row = samples[arm] = json.loads(p.stdout.readline())
                    require(
                        row["binary"] == (doc["native"] if arm == "current" else None), "binary"
                    )
                    require(row["calls"] == dispatch(size, arm, not i), "paths")
                require(len({(v["inputs"], v["output"]) for v in samples.values()}) == 1, "parity")
                visits.append(dict(order=order, samples=samples))
                target.write_bytes(encode(doc) + b"\n")
            print(size, "timed rounds", len(visits) - 1, flush=True)
        for p in processes.values():
            p.stdin.close()
            require(p.wait(timeout=60) == 0, "worker")
    finally:
        for p in processes.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(
        doc["grid"] == sha(folder / "sky.npy") and schedule.host() == doc["host"], "input and host"
    )
    doc["complete"] = True
    target.write_bytes(encode(doc) + b"\n")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        worker(Path(sys.argv[1]), sys.argv[2])
