"""Execute the fixed 107-statement spectral analysis in one fresh process."""

import ast
import copy
import hashlib
import importlib.metadata
import io
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from capture import Capture

HERE = Path(__file__).resolve().parent

SOURCE = "c581020b916a7e0c0c3c7cc953a5f5a20c0819c3d79bfb52e8833a918903c85a"


def read(name):
    return json.loads((HERE / name).read_bytes())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(name, value):
    with open(name, "x") as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def inputs():
    folder = Path(os.environ["GAMMAPY_DATA"])
    files = read("inputs.json")
    assert len(files) == 7
    for key, (_, digest) in files.items():
        assert sha(folder / key) == digest
    return folder


def units(folder):
    script = folder / "spectral_analysis.py"
    assert sha(script) == SOURCE
    lines = script.read_bytes().decode().splitlines(keepends=True)
    items = []
    for node, row in zip(ast.parse("".join(lines)).body, read("statements.json"), strict=True):
        code = "".join(lines[node.lineno - 1 : node.end_lineno])
        assert node.lineno == row["line"] and node.end_lineno == row["end_line"]
        assert (
            row["index"] == len(items)
            and hashlib.sha256(code.encode()).hexdigest() == row["sha256"]
        )
        items.append(
            compile("\n" * (node.lineno - 1) + code, str(script), "exec", dont_inherit=True)
        )
    assert len(items) == 107
    return script, items


def bindings():
    from astropy.coordinates import ICRS, Galactic
    from astropy.wcs import WCS

    return (
        WCS.__deepcopy__,
        *(
            (cls in copy._deepcopy_dispatch, copy._deepcopy_dispatch.get(cls))
            for cls in (ICRS, Galactic)
        ),
    )


def seen(items):
    return [
        [
            w.category.__module__,
            w.category.__qualname__,
            str(w.message),
            Path(w.filename).name,
            w.lineno,
        ]
        for w in items
    ]


def run(role, mode, install):
    assert mode == "gate" and role in ("A", "C")
    assert sys.gettrace() is sys.getprofile() is None
    assert len(os.sched_getaffinity(0)) == 1 and os.environ["PYTHONHASHSEED"] == "0"
    assert all(
        os.environ[k + "_NUM_THREADS"] == "1"
        for k in ("OMP", "OPENBLAS", "NUMEXPR", "RAYON", "MKL")
    )
    assert not os.environ.get("RASTROPY_DISABLE_ACCELERATION")
    source, items = units(inputs())
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    import astropy
    import gammapy
    import matplotlib
    import matplotlib.pyplot as plt
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.table import Table
    from astropy.time import Time
    from pydantic import BaseModel

    assert (astropy.__version__, gammapy.__version__, np.__version__, matplotlib.__version__) == (
        "7.2.4",
        "2.2",
        "2.5.5",
        "3.11.2",
    )
    assert matplotlib.get_backend().lower() == "agg"
    prepared = {}
    for code in items[1:16]:
        exec(code, prepared)
    assert "rastropy" not in sys.modules
    before = bindings()
    active = role == "C"
    native = None
    if active:
        import rastropy as r
        import rastropy._metadata_copy

        assert Path(r.__file__).resolve().is_relative_to(install)
        native = sha(Path(r._native.__file__))
        assert r._native.build_info()["profile"] == "release"
    assert before == bindings()
    libraries = {
        d.metadata["Name"].lower().replace("_", "-"): d.version
        for d in importlib.metadata.distributions()
        if d.metadata["Name"].lower() != "rastropy"
    }
    write(
        "identity.json",
        dict(
            role=role,
            mode=mode,
            script=sha(Path(__file__)),
            source=sha(source),
            observer=sha(HERE / "capture.py"),
            native=native,
            libraries=libraries,
            reference=[
                sha(Path(importlib.import_module(k).__file__))
                for k in (
                    "astropy.wcs.wcs",
                    "astropy.wcs._wcs",
                    "astropy.coordinates.baseframe",
                    "astropy.units.core",
                    "gammapy.stats.fit_statistics_cython",
                    "copy",
                )
            ],
        ),
    )
    cap = Capture(Path.cwd(), np, u, Table, Time, SkyCoord, BaseModel)
    roots = read("checkpoints.json")
    scope = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    wall = time.perf_counter_ns
    cpu = time.process_time_ns
    ticks = []
    snapshots = []
    warn = []
    start = wall()
    with (
        open("progress.jsonl", "x") as journal,
        warnings.catch_warnings(record=True) as log,
        r.capture_dispatch() if active and mode == "gate" else nullcontext() as dispatch,
    ):

        def stamp():
            return wall(), cpu()

        enter = stamp()
        with r.accelerate_metadata_copies() if active else nullcontext() as metadata:
            ready = stamp()
            for i, code in enumerate(items):
                pos = len(log)
                t = stamp()
                exec(code, scope)
                end = stamp()
                ticks.append((i, t, end))
                after = len(log)
                if str(i) in roots:
                    snap = cap.snapshot(scope, i, roots[str(i)], final=i == 106)
                    write(f"checkpoint-{i:03}.json", snap)
                    snapshots.append(i)
                warn.append([seen(log[pos:after]), seen(log[after:])])
                print(
                    json.dumps(
                        [i, round((end[0] - t[0]) / 1e9, 5), round((wall() - start) / 1e9, 3)]
                    ),
                    file=journal,
                    flush=True,
                )
            exiting = stamp()
        restored = stamp()
    assert bindings() == before
    if active:
        assert metadata.restored and metadata.hits > 0
        assert metadata.hits == dispatch[("metadata.deepcopy", "rust", "")]
        assert all(m.deepcopy is copy.deepcopy for m in metadata.modules)
    assert not any(n == "rastropy" or n.startswith("rastropy.") for n in sys.modules) or active
    assert len(snapshots) == 19 and scope["obs_ids"] == [23523, 23526, 23559, 23592]
    assert scope["exclusion_mask"].data.shape == (150, 150)
    assert scope["result_joint"].success and scope["result_stacked"].success
    stats = [float(scope[k].total_stat) for k in ("result_joint", "result_stacked")]
    assert stats == [86.11856659141594, 8.19809348750123], stats
    products = sorted(p for p in Path("spectrum_analysis").rglob("*") if p.is_file())
    assert len(products) == 5
    files = {str(p): sha(p) for p in products}
    plots = []
    with warnings.catch_warnings(record=True) as render:
        for i in plt.get_fignums():
            fig = plt.figure(i)
            f = io.BytesIO()
            fig.savefig(f, format="png", dpi=100)
            name = f"plot-{i:02}.png"
            if mode == "gate":
                Path(name).write_bytes(f.getvalue())
            plots.append([i, len(fig.axes), hashlib.sha256(f.getvalue()).hexdigest()])
    calls = {"|".join(k): v for k, v in (dispatch or {}).items()}
    inputs()
    assert len(plots) > 0 and len(list(Path("arrays").glob("*.npy"))) > 0
    write(
        "outcome.json",
        dict(
            role=role,
            mode=mode,
            enter=enter,
            ready=ready,
            ticks=ticks,
            exiting=exiting,
            restored=restored,
            calls=calls,
            metadata=metadata.snapshot() if active else None,
            stats=stats,
            files=files,
            plots=plots,
            warnings=warn,
            render_warnings=seen(render),
            checkpoints=snapshots,
            peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        ),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    run(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
