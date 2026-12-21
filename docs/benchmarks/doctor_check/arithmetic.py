"""Isolate four multiply-adds in a private copy of the installed Astropy 7.2.4 BLS C source."""

import argparse
import ctypes as ct
import platform
import subprocess
import tempfile
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.weighted_bls import study

SOURCE = "6458ffbcde80439da9cc7a225a682b48d7e93fcf3dbc6c1ff5f8bbf4d3e3db33"
STEPS = ("sum", "fold", "bin", "center")
FLAGS = (
    "-O3",
    "-mfma",
    "-fno-fast-math",
    "-fno-math-errno",
    "-ffp-contract=off",
    "-shared",
    "-fPIC",
)
CHUNK = 100000


def variant(active):
    require(set(active) <= set(STEPS) and len(set(active)) == len(active), "operations")
    payload = Path(_impl.__file__).with_name("bls.c").read_bytes()
    require(astropy.__version__ == "7.2.4" and digest(payload) == SOURCE, "reference C source")
    # The original license remains in the source. Only the temporary translation
    # unit is edited. The installed package and both public wheels are read-only.
    lines = payload.decode("ascii").splitlines(keepends=True)
    edits = {
        "sum": (121, "sum_y = fma(y[i], ivar[i], sum_y);"),
        "fold": (41, "return fma(-period, floor(x / period), x);"),
        "bin": (153, "mean_y[ind] = fma(y[n], ivar[n], mean_y[ind]);"),
        "center": (
            217,
            "best_phase[p] = fmod(fma(n, bin_duration, 0.5 * best_duration[p]) + min_t, period);",
        ),
    }
    for key in active:
        line, code = edits[key]
        lines[line - 1] = code + "\n"
    return "".join(lines).encode("ascii")


def build(folder, active):
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "x86 Linux")
    features = Path("/proc/cpuinfo").read_text().split("flags", 1)[1].splitlines()[0].split()
    require({"fma", "avx"} <= set(features), "AVX and FMA")
    payload = variant(active)
    path = folder / "replay.so"
    args = ["cc", *FLAGS, "-x", "c", "-", "-o", str(path), "-lm"]
    subprocess.run(args, check=True, input=payload)
    compiler = subprocess.check_output(["cc", "--version"], text=True).splitlines()[0]
    func = ct.CDLL(str(path.resolve())).run_bls
    v = np.ctypeslib.ndpointer(dtype=np.float64, ndim=1, flags=("C_CONTIGUOUS", "ALIGNED"))
    n = ct.c_int
    func.argtypes = [n, v, v, v, n, v, n, v, n, n, *([v] * 7)]
    func.restype = n
    info = dict(
        compiler=compiler,
        flags=list(FLAGS),
        base=SOURCE,
        variant=digest(payload),
        active=list(active),
    )
    return func, info


def run_grid(func, series, key, folder):
    """Call the C routine only with the checked, fixed J1637 arrays."""
    x, mag, err = series[:3]
    t, y, w = x - x.min(), mag - np.median(mag), 1.0 / err**2
    p, width, _ = grid(key, np.ptp(t))
    require(t.shape == y.shape == w.shape == (897,) and t[0] == 0, "sample")
    require(np.isfinite([t, y, w]).all() and np.all(w > 0), "input")
    require(
        (len(p), len(width)) == {"short": (1820011, 8), "long": (10920062, 13)}[key], "trial counts"
    )
    require(0 < width.min() <= width.max() < p.min() <= p.max() <= 0.1, "period range")
    require(p.max() * 10 / width.min() <= 2001, "bin limit")
    arrays = {
        name: np.lib.format.open_memmap(
            folder / f"{key}-{name}.npy", mode="w+", dtype="<f8", shape=p.shape
        )
        for name in SCIENCE
    }
    arrays["period"][:] = p
    for i in range(0, len(p), CHUNK):
        section = slice(i, i + CHUNK)
        periods = p[section]
        out = [arrays[k][section] for k in SCIENCE[1:]]
        status = func(len(t), t, y, w, len(periods), periods, len(width), width, 10, 0, *out)
        require(status == 0 and all(np.isfinite(q).all() for q in out), "defined outputs")
    hashes = {name: digest(value) for name, value in arrays.items()}
    require(hashes["power"] == hashes["depth_snr"], "SNR objective")
    print(key, len(p), hashes["power"], int(arrays["power"].argmax()), flush=True)
    return hashes


def regenerate(folder, active):
    folder.mkdir(exist_ok=False)
    series, meta = study.prepare(0, False)
    with tempfile.TemporaryDirectory() as tmp:
        func, info = build(Path(tmp), active)
        hashes = {k: run_grid(func, series, k, folder) for k in BANDS}
    doc = dict(**info, inputs=meta, hashes=hashes)
    (folder / "arithmetic.json").write_bytes(canonical(doc) + b"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--fuse", nargs="+", choices=STEPS, default=())
    options = p.parse_args()
    regenerate(options.directory, options.fuse)
