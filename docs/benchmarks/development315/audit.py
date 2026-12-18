"""Compare every real callback with the reference, including the padded backing array."""

import hashlib
import json
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.convolution import convolve_fft
from run import INPUT

import rastropy as rt
from docs.benchmarks.development275.schedule import require, sha
from examples.hi4pi_smooth import smooth


def observe(fn, *a, **kw):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        arr = fn(*a, **kw)
    return arr, [(v.category.__name__, str(v.message)) for v in w]


def state(a):
    return (a.shape, a.strides, a.dtype.str, a.flags.num, a.tobytes())


def run(source):
    require(sha(source) == INPUT, "input")
    calls = 0
    transcript = hashlib.sha256()
    with (
        TemporaryDirectory() as tmp,
        rt.reuse_fft_kernels() as fast,
        rt.capture_dispatch() as counts,
    ):

        def compare(image, kernel, **kw):
            nonlocal calls
            before = state(image), state(kernel.array)
            ref, w = observe(convolve_fft, image, kernel, **kw)
            val, m = observe(fast, image, kernel, **kw)
            require(w == m and type(ref) is type(val) is np.ndarray, "result type and warnings")
            require(state(ref) == state(val) and state(ref.base) == state(val.base), "result")
            require(before == (state(image), state(kernel.array)), "inputs")
            require(not np.shares_memory(image, val), "view")
            transcript.update(val.base.tobytes())
            calls += 1
            return val

        output = Path(tmp) / "output.fits"
        result = smooth(source, output, compare)
        require(result.shape == (450, 150, 150) and calls == 381, "all channels")
        digest = sha(output)
    require(
        sha(source) == INPUT
        and counts["convolution.convolve_fft", "rust", "reused spectrum and weights"] == 380,
        "restoration",
    )
    return dict(
        source=INPUT,
        planes=calls,
        backing=transcript.hexdigest(),
        output=digest,
        routes={"|".join(k): v for k, v in counts.items()},
    )


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2, sort_keys=True))
