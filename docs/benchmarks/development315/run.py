"""Complete FITS to FITS spatial smoothing on three overlapping sets of channels."""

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
from importlib.metadata import version
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
TIERS = {"medium": 32, "large": 225, "super": 450}
ARMS = ("stock", "control", "numpy", "current")
INPUT = "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7"
FILES = [
    "build.rs",
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "rust/src/fft_planes.rs",
    "rust/src/lib.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/convolution/__init__.py",
    "src/rastropy/convolution/_planes.py",
    "examples/hi4pi_smooth.py",
    ".github/workflows/hi4pi-smoothing.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development264/radio/pyproject.toml",
    "docs/benchmarks/development264/radio/uv.lock",
    *("docs/benchmarks/development315/" + p for p in ("run.py", "measure.sh", "METHOD.md")),
]


def numpy_control(stock):
    # Independent control specialized for the example's fixed keyword set, kernel,
    # contiguous float32 planes and one array shape. No Rust validation costs.
    import numpy as np

    cached = None

    def apply(image, kernel, **kwargs):
        nonlocal cached
        require(
            kwargs == {"normalize_kernel": True}
            and image.shape == (150, 150)
            and image.dtype == np.dtype("f4"),
            "callback",
        )
        mask = ~np.isfinite(image)
        key = kernel.array.tobytes(), mask.tobytes()
        if cached is None or cached[0] != key:
            transforms = []

            def capture(x):
                y = np.fft.fftn(x)
                transforms.append((x, y))
                return y

            result = stock(image, kernel, fftn=capture, **kwargs)
            weights = transforms[2][0]
            cached = (key, transforms[1][1], weights, weights < 10 * np.finfo(complex).eps)
            return result
        _, spectrum, weights, empty = cached
        padded = np.zeros_like(weights)
        region = tuple(slice(p // 2 - 75, p // 2 + 75) for p in weights.shape)
        padded[region] = image
        padded[region][mask] = 0
        product = np.fft.fftn(padded) * spectrum
        require(not np.isnan(product).any(), "unexpected NaN")
        product *= 1
        with np.errstate(divide="ignore", invalid="ignore"):
            result = np.fft.ifftn(product) / weights
        result[empty] = 0
        return result[region].real

    return apply


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def worker(folder, tier, arm):
    import numpy as np
    from astropy import convolution

    from examples.hi4pi_smooth import smooth

    n = TIERS[tier]
    source = folder / "hi4pi.fits"
    dest = folder / (arm + ".fits")
    require(sha(source) == INPUT and "rastropy" not in sys.modules, "worker input")
    original = convolution.convolve_fft
    active = arm == "current"
    binary = None
    if active:
        sys.path.insert(0, str(folder / "site"))
        import rastropy as rt
        from rastropy.convolution import _planes

        path = Path(rt._native.__file__).resolve()
        require((folder / "site") in path.parents and _planes._ready(), "wheel")
        require(rt._native.build_info()["profile"] == "release", "release")
        require(
            sha(Path(_planes.__file__)) == sha(ROOT / "src/rastropy/convolution/_planes.py"), "code"
        )
        binary = sha(path)
    info = dict(
        binary=binary,
        arm=arm,
        cpu=host()["cpus"],
        pid=os.getpid(),
        versions={s: version(s) for s in ("astropy", "numpy", "scipy", "spectral-cube")},
    )
    print(json.dumps(info), flush=True)
    for line in sys.stdin:
        trace = int(line) == 0
        gc.collect()
        with (
            warnings.catch_warnings(record=True) as seen,
            rt.capture_dispatch() if active and trace else nullcontext({}) as calls,
        ):
            warnings.simplefilter("always")
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            context = (
                rt.reuse_fft_kernels()
                if active
                else nullcontext(numpy_control(original) if arm == "numpy" else original)
            )
            with context as fn:
                result = smooth(source, dest, fn, n)
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
        require(
            convolution.convolve_fft is original and ("rastropy" in sys.modules) == active,
            "isolation",
        )
        if active:
            require(rt.convolution.convolve_fft is original, "restore")
        mask = result.mask.include()
        obs = dict(
            data=digest(result._data),
            dtype=result._data.dtype.str,
            shape=list(result.shape),
            strides=list(result._data.strides),
            mask=digest(mask),
            valid=int(mask.sum()),
            planes=int(mask.any(axis=(1, 2)).sum()),
            wcs=digest(result.spectral_axis.value),
            units=[str(result.unit), str(result.spectral_axis.unit)],
            file=sha(dest),
            size=dest.stat().st_size,
            warnings=[[w.category.__module__, w.category.__name__, str(w.message)] for w in seen],
        )
        require(obs["shape"] == [n, 150, 150] and 1 < obs["planes"] <= n and np.any(mask), "volume")
        dest.unlink()
        del result, mask, context, fn
        print(
            json.dumps(
                dict(
                    wall=wall,
                    cpu=cpu,
                    peak=resource.getrusage(0).ru_maxrss,
                    obs=obs,
                    calls={"|".join(k): v for k, v in calls.items()},
                ),
                allow_nan=False,
            ),
            flush=True,
        )
    require(sha(source) == INPUT, "changed source")


def read(p):
    line = p.stdout.readline()
    require(bool(line), "worker exited")
    return json.loads(line)


def sources():
    return {p: sha(ROOT / p) for p in FILES}


def run(folder, tier):
    source = folder / "hi4pi.fits"
    require(sha(source) == INPUT, "cube")
    doc = dict(
        tier=tier,
        host=host(),
        source=sources(),
        input=INPUT,
        processes={},
        rounds=[],
        complete=False,
    )
    output = folder / "measurements.json"
    require(not output.exists(), "existing record")
    (wheel,) = (folder / "wheels").glob("*.whl")
    doc["wheel"] = sha(wheel)
    workers = {}

    def save():
        scratch = folder / "temp.json"
        scratch.write_text(json.dumps(doc, sort_keys=True, allow_nan=False) + "\n")
        scratch.replace(output)

    try:
        for arm in ARMS:
            workers[arm] = subprocess.Popen(
                [sys.executable, "-Bs", __file__, str(folder), tier, arm],
                stdout=subprocess.PIPE,
                stdin=subprocess.PIPE,
                text=True,
                cwd=ROOT,
            )
            doc["processes"][arm] = read(workers[arm])
        for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
            group = dict(index=i, order=order, samples={})
            doc["rounds"].append(group)
            for arm in order:
                p = workers[arm]
                print(i, file=p.stdin, flush=True)
                value = read(p)
                group["samples"][arm] = value
                obs = doc.setdefault("reference", value["obs"])
                save()
                require(obs == value["obs"], "observations")
                expected = (
                    {
                        "convolution.convolve_fft|rust|reused spectrum and weights": obs["planes"]
                        - 1,
                        "convolution.convolve_fft|astropy|prepare": 1,
                    }
                    if i == 0 and arm == "current"
                    else {}
                )
                require(value["calls"] == expected, "routes")
                del value["obs"]
            print(tier, i, order, flush=True)
    finally:
        for p in workers.values():
            p.stdin.close()
        codes = [p.wait() for p in workers.values()]
    require(codes == [0] * 4 and sha(source) == INPUT and doc["source"] == sources(), "clean exit")
    doc["complete"] = True
    save()


if __name__ == "__main__":
    args = sys.argv[1:]
    (worker if len(args) == 3 else run)(Path(args[0]).resolve(), *args[1:])
