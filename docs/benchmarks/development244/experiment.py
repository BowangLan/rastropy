"""Compare unmodified CCDProc and Astropy on six observed CCD bias frames."""

import gc
import hashlib
import json
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import ccdproc
import numpy as np
from astropy.nddata import CCDData
from astropy.stats import SigmaClip, SigmaClippedStats, sigma_clipped_stats, sigma_clipping
from astropy.utils import iers

HERE = Path(__file__).resolve().parent
NATIVE = "7c59ff620e3480808c06d78c796b9eedeee1ad8578cef181b323dd8f3f27fa0d"
DIMS = {"medium": (256, 256), "large": (1024, 1024), "full": (4128, 2080)}
ROLES = "ABCD"
HOOKS = ("_sigmaclip_noaxis", "_sigmaclip_fast", "_sigmaclip_withaxis")
ORIGINAL = tuple(vars(SigmaClip)[n] for n in HOOKS)
MEM = 400_000_000
ALIAS = ccdproc.combine


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(a):
    return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast("B")).hexdigest()


def stamp(a):
    return dict(
        typename=type(a).__name__,
        shape=list(a.shape),
        dtype=a.dtype.str,
        strides=list(a.strides),
        flags=a.flags.num,
        base=type(a.base).__name__,
        digest=digest(a),
    )


def state(ccd):
    return dict(
        data=stamp(ccd.data),
        unit=str(ccd.unit),
        cls=type(ccd).__name__,
        mask=None if ccd.mask is None else stamp(ccd.mask),
        uncertainty=None
        if ccd.uncertainty is None
        else dict(
            data=stamp(ccd.uncertainty.array),
            unit=str(ccd.uncertainty.unit),
            cls=type(ccd.uncertainty).__name__,
            linked=ccd.uncertainty.parent_nddata is ccd,
        ),
        header=hashlib.sha256(ccd.meta.tostring().encode()).hexdigest(),
        wcs=None
        if ccd.wcs is None
        else hashlib.sha256(ccd.wcs.to_header().tostring().encode()).hexdigest(),
    )


def identity(paths, lib):
    if lib is None:
        assert "rastropy" not in sys.modules
    else:
        assert sha(lib._native.__file__) == NATIVE and lib._native.short_stack_fp_supported()
    files = json.loads((HERE.parent / "development236/inputs.json").read_bytes())["lfc"]
    assert all(sha(p) == files[p.name] for p in paths)
    assert tuple(vars(SigmaClip)[n] for n in HOOKS) == ORIGINAL
    return dict(
        python=platform.python_version(),
        astropy=astropy.__version__,
        ccdproc=ccdproc.__version__,
        numpy=np.__version__,
        script=sha(__file__),
        ccd=sha(ccdproc.combiner.__file__),
        clip=sha(sigma_clipping.__file__),
        native=None if lib is None else NATIVE,
        adapter=None if lib is None else sha(lib._sigma_axis.__file__),
        scope=None if lib is None else sha(lib._sigma_scope.__file__),
        reductions=None if lib is None else sha(lib._exposure.__file__),
        whole=None if lib is None else sha(lib._ccd_stack.__file__),
        inputs={p.name: files[p.name] for p in paths},
        hash_seed=os.getenv("PYTHONHASHSEED"),
        threads=[
            os.getenv(k + "_NUM_THREADS") for k in ("OMP", "OPENBLAS", "MKL", "NUMEXPR", "RAYON")
        ],
        affinity=sorted(os.sched_getaffinity(0)),
        err=np.geterr(),
        bufsize=np.getbufsize(),
    )


def images(paths, size):
    n, m = DIMS[size]
    return [CCDData.read(p, unit="adu")[:n, :m] for p in paths]


def descriptors():
    return (
        *[vars(SigmaClip)[n] for n in HOOKS],
        *[vars(SigmaClippedStats)[n] for n in ("mean", "median", "std", "var", "sum")],
        ccdproc.Combiner.average_combine,
        ccdproc.Combiner.sum_combine,
        ccdproc.Combiner.median_combine,
        ccdproc.combine,
        ccdproc.combiner.combine,
    )


BASE = descriptors()


def schedule(stage):
    for size in DIMS:
        for job in ("average", "median", "sum", "stats"):
            if stage == "reference":
                yield size, job, -1, "A"
            elif stage == "gate":
                for role in "CD":
                    yield size, job, -1, role
            elif job != "sum":
                for role in ROLES:
                    yield size, job, -1, role
                for turn in range(8):
                    for k in (0, 1, 3, 2):
                        yield size, job, turn, ROLES[(k + turn) % 4]


def arrays(parts, x, expected):
    hashes = []
    layout = []
    for iq, key in enumerate(("master", "median", "std")):
        h = hashlib.sha256()
        rows = []
        for s, part in enumerate(parts):
            plane = part[iq]
            assert type(plane) is np.ndarray and not np.shares_memory(plane, x)
            assert not any(np.shares_memory(plane, p) for p in part if p is not plane)
            assert plane.shape == (min(256, x.shape[1] - 256 * s), x.shape[2])
            h.update(memoryview(plane).cast("B"))
            rows.append(stamp(plane))
        assert h.hexdigest() == expected[key], key
        hashes.append(h.hexdigest())
        layout.append(rows)
    frames = [digest(a) for a in x]
    assert frames == expected["frames"]
    return dict(layout=layout, planes=hashes, inputs=frames)


def trial(paths, x, lib, local, task, expected):
    size, job, turn, role = task
    is_stats = job == "stats"
    ctx = nullcontext
    fn = sigma_clipped_stats
    if role == "C":
        ctx = lib.accelerate_sigma_clip if is_stats else lib.accelerate_ccdproc
    elif role == "D":
        if is_stats:
            fn = local.sigma_clipped_stats
        else:
            ctx = lib.accelerate_ccdproc
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib and turn < 0 else nullcontext() as counts,
    ):
        warnings.simplefilter("always")
        cpu0 = time.process_time_ns()
        start = time.perf_counter_ns()
        with ctx() as scope:
            if is_stats:
                loaded = None
                parts = [
                    fn(
                        np.ascontiguousarray(x[:, i : i + 256]),
                        sigma=2.0,
                        maxiters=1,
                        cenfunc="mean",
                        axis=0,
                    )
                    for i in range(0, x.shape[1], 256)
                ]
            else:
                frames = images(paths, size)
                loaded = time.perf_counter_ns()
                combine = ALIAS if role == "C" else ccdproc.combine
                master = combine(
                    frames,
                    method=job,
                    sigma_clip=True,
                    sigma_clip_low_thresh=2.0,
                    sigma_clip_high_thresh=2.0,
                    mem_limit=MEM,
                )
        finish = time.perf_counter_ns()
        cpu = time.process_time_ns() - cpu0
        assert descriptors() == BASE
        if not is_stats and role in "CD":
            assert scope.restored and scope.fused == int(role == "D")
        if is_stats:
            observed = arrays(parts, x, expected)
        else:
            assert all(not np.shares_memory(master.data, f.data) for f in frames)
            observed = dict(master=state(master), inputs=[state(f) for f in frames])
            master_state = observed["master"]
            data, err = {
                "average": ("master", "uncertainty"),
                "median": ("median", "median_error"),
                "sum": ("total", "sum_error"),
            }[job]
            assert master_state["data"]["digest"] == expected[data]
            assert master_state["uncertainty"]["data"]["digest"] == expected[err]
            assert master_state["mask"]["digest"] == expected["bad"]
        stream = [[w.category.__module__, w.category.__name__, str(w.message)] for w in seen]
        assert len(stream) == (0 if is_stats else 6)
    return dict(
        size=size,
        job=job,
        turn=turn,
        role=role,
        start=start,
        loaded=loaded,
        finish=finish,
        cpu=cpu,
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed=observed,
        warnings=stream,
        dispatch=None if counts is None else [[*k, n] for k, n in sorted(counts.items())],
    )


def routes(size, job, role):
    if role in "AB":
        return []
    chunks = {"medium": 1, "large": 4, "full": 17}[size]
    tiles = (
        {"medium": 1, "large": 2, "full": 10}[size]
        if job == "median"
        else 6
        if size == "full"
        else 1
    )
    if job == "stats":
        if role == "D":
            return [["stats.sigma_clipped_stats", "rust", "stack summary", chunks]]
        return [["stats.SigmaClip", "rust", "stack", chunks]] + [
            ["stats.SigmaClippedStats." + k, "rust", "exposure reduction", chunks]
            for k in ("mean", "median", "std")
        ]
    if role == "D":
        return [["ccdproc.combine", "rust", job, 1]]
    return [
        ["ccdproc.Combiner." + job + "_combine", "rust", "exposure reduction", tiles],
        ["stats.SigmaClip", "rust", "stack callbacks", tiles],
    ]


def run(folder, dest, stage, install):
    assert stage in ("reference", "gate", "measure")
    iers.conf.auto_download = False
    astropy.log.setLevel("ERROR")
    paths = [folder / f"ccd.{i:03d}.0.fits" for i in range(1, 7)]
    lib = local = None
    if stage != "reference":
        import rastropy as lib
        import rastropy._ccd_stack
        import rastropy._exposure
        import rastropy._sigma_scope
        import rastropy.stats as local

        assert all(
            Path(m.__file__).resolve().is_relative_to(install.resolve())
            for m in (
                lib,
                lib._native,
                lib._sigma_axis,
                lib._sigma_scope,
                lib._exposure,
                lib._ccd_stack,
                local,
            )
        )
        assert not os.getenv("RASTROPY_DISABLE_ACCELERATION")
        ref = [json.loads(s) for s in (dest / "reference.jsonl").read_bytes().splitlines()]
        assert len(ref) == 14 and ref[0]["identity"] == ref[-1]["complete"]
        refs = {(r["size"], r["job"]): r for r in ref[1:-1]}
        if stage == "measure":
            from verify import gate

            gate(dest)
    expected = json.loads((HERE / "raw/oracle.json").read_bytes())
    ident = identity(paths, lib)
    assert ident["threads"] == ["1"] * 5 and ident["affinity"] == [2] and ident["hash_seed"] == "0"
    with (dest / f"{stage}.jsonl").open("x") as stream:

        def emit(row):
            print(json.dumps(row, allow_nan=False, separators=(",", ":")), file=stream, flush=True)

        emit(dict(identity=ident))
        x = None
        for task in schedule(stage):
            size, job, turn, role = task
            if job != "stats":
                x = None
            elif x is None:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    x = np.stack([a.data for a in images(paths, size)]).astype(float)
            print(*task, flush=True)
            r = trial(paths, x, lib, local, task, expected[size])
            emit(r)
            if lib:
                for key in ("observed", "warnings"):
                    assert r[key] == refs[size, job][key], (task, key)
                if turn < 0:
                    assert r["dispatch"] == routes(size, job, role), r["dispatch"]
        assert identity(paths, lib) == ident
        emit(dict(complete=ident))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
