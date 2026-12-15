"""Replay the official radio cube analysis and a separate IRSA map variant offline."""

import argparse
import gc
import hashlib
import io
import json
import os
import platform
import resource
import sys
import warnings
from contextlib import ExitStack, redirect_stdout
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns as clock

SOURCES = {
    "cube-original.ipynb": "46c8b18162a6d27a87b001e2d14926e60d3c927b08dd692e10db3aaa62ef33a1",
    "hi4pi.fits": "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7",
    "hhli.fits": "e22ed20571506ab160984f8ca37595ac06afb201396736eec3d3ccdcb9f400fb",
}
SCOPES = ("fits", "geometry", "quantities", "spectral", "frame_copies")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(folder, map_variant):
    for name, expected in SOURCES.items():
        if name == "hhli.fits" and not map_variant:
            continue
        with (folder / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Input mismatch {name}")


def array(value, np):
    a = np.asarray(value)
    return {
        "type": type(value).__qualname__,
        "shape": a.shape,
        "strides": a.strides,
        "unit": str(getattr(value, "unit", "")),
        "dtype": a.dtype.str,
        "writable": a.flags.writeable,
        "c_order": sha(a.tobytes()),
        "finite": int(np.isfinite(a).sum()),
    }


def observe(ns, mapped, plots):
    np = ns["np"]
    data = {}
    for key in ("cube", "sub_cube", "sub_cube_slab", "moment_0", "moment_1", "hi_column_density"):
        v = ns[key]
        values = v.unmasked_data[:] if key.startswith(("cube", "sub_cube")) else v
        data[key] = {
            "values": array(values, np),
            "wcs": sha(v.wcs.to_header().tostring().encode()),
            "mask": array(v.mask.include(), np) if v.mask is not None else None,
        }
    for key in ("lon", "lat"):
        data[key] = array(ns[key], np)
    if mapped:
        for key in (
            "himage_nan_locs",
            "herschel_data_nonans",
            "image_nan_locs",
            "rescaled_herschel_data_nonans",
            "_",
        ):
            data[key] = array(ns[key], np)
        data["input_unit"] = ns["herschel_header"]["BUNIT"]
        data["out_header"] = sha(ns["rescaled_herschel_imagehdu"].header.tostring().encode())
        data["alias"] = ns["shared_pixels"]
        data["closed_hhli"] = ns["IR_images"]["HERSCHEL"][0]["350"]._file.closed
    data["closed"] = ns["hi_data"]._file.closed
    data["plots"] = [array(np.asarray(p.canvas.buffer_rgba()), np) for p in plots]
    return data


def once(folder, program, ns, mapped, package):
    stdout = io.StringIO()
    counts = {}
    with warnings.catch_warnings(record=True) as seen, redirect_stdout(stdout):
        start = clock()
        with ExitStack() as stack:
            if package:
                counts = stack.enter_context(package.capture_dispatch())
                for name in SCOPES:
                    stack.enter_context(getattr(package, f"accelerate_{name}")())
            for i, cell in program.items():
                if i < 34:
                    exec(cell, ns)
            moments = clock()
            if mapped:
                # Supply the sole consumed HDU list. No live query or tar extraction.
                hdus = stack.enter_context(ns["fits"].open(folder / "hhli.fits"))
                ns["IR_images"] = {"HERSCHEL": [{"350": hdus}]}
                for i, cell in program.items():
                    if i >= 43:
                        exec(cell, ns)
                ns["shared_pixels"] = ns["herschel_imagehdu"].data is ns["herschel_data_nonans"]
            analysis = clock()
            plots = [ns["plt"].figure(i) for i in ns["plt"].get_fignums()]
            for plot in plots:
                plot.canvas.draw()
        end = clock()
        result = observe(ns, mapped, plots)
        result["stdout"] = sha(stdout.getvalue().encode())
        result["warnings"] = [[w.category.__name__, str(w.message)] for w in seen]
    ns["plt"].close("all")
    return {
        "observed": result,
        "dispatch": [[*k, v] for k, v in sorted(counts.items())],
        "ns": {
            "hi": moments - start,
            "map": analysis - moments,
            "render_exit": end - analysis,
            "total": end - start,
        },
    }


def run(folder, backend, repeats):
    checked(folder, True)
    notebook = json.loads((folder / "cube-original.ipynb").read_bytes())
    cells = {
        i: compile("".join(c["source"]), f"<cell {i}>", "exec")
        for i, c in enumerate(notebook["cells"])
        if c["cell_type"] == "code"
    }
    ns = {"hi_datafile": str(folder / "hi4pi.fits")}
    exec(cells.pop(1), ns)
    del cells[3]
    package = None
    if backend == "scoped":
        import rastropy as package
    records = []
    for i in range(repeats):
        for mapped in (False, True) if i % 2 == 0 else (True, False):
            gc.collect()
            row = once(folder, cells, ns.copy(), mapped, package)
            records.append({"hhli": mapped, "iteration": i, **row})
    if backend == "stock" and "rastropy" in sys.modules:
        raise ValueError("Contaminated stock run")
    checked(folder, True)
    return {
        "runner": sha(Path(__file__).read_bytes()),
        "lock": sha(Path(__file__).with_name("uv.lock").read_bytes()),
        "sources": SOURCES,
        "backend": backend,
        "versions": {
            p: version(p)
            for p in (
                "numpy",
                "scipy",
                "astropy",
                "astroquery",
                "spectral-cube",
                "matplotlib",
                "reproject",
            )
        },
        "python": platform.python_version(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "runs": records,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--backend", choices=["stock", "scoped"], required=True)
    p.add_argument("--repeats", type=int, choices=range(1, 21), default=4)
    args = p.parse_args()
    report = run(args.folder, args.backend, args.repeats)
    with args.output.open("x") as stream:
        print(json.dumps(report, sort_keys=True, allow_nan=False, indent=2), file=stream)
