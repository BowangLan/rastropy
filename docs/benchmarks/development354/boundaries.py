"""Compare both admission edges with a full reference call one array at a time."""

import hashlib
import json
import warnings

import numpy as np
from astropy.visualization import ImageNormalize, SqrtStretch
from matplotlib import colormaps

import rastropy as rt
from docs.benchmarks.development275.schedule import require


def signature(a):
    description = [type(a).__name__, a.shape, a.dtype.str, a.strides, a.flags.writeable]
    digest = hashlib.sha256(json.dumps(description).encode())
    digest.update(memoryview(np.asarray(a)))
    if type(a) is np.ma.MaskedArray:
        digest.update(memoryview(a.mask))
    return digest.hexdigest()


def compare(n, normalize):
    if normalize:
        x = np.arange(n, dtype=np.uint8).reshape(1, n)
        call = ImageNormalize(vmin=11.0, vmax=240.0, stretch=SqrtStretch(), clip=True)
        kw = {}
    else:
        x = np.empty((1, n))
        samples = np.linspace(-0.1, 1.1, 65536)
        for i in range(0, n, samples.size):
            part = x[0, i : i + samples.size]
            part[:] = samples[: part.size]
        call = colormaps["viridis"]
        kw = {"bytes": True}
    x.flags.writeable = False
    before = signature(x)
    reference = signature(call(x, **kw))
    with rt.capture_dispatch() as hits, rt.accelerate_image_rendering():
        actual = signature(call(x, **kw))
    require(before == signature(x) and reference == actual, "pixels")
    require(sum(hits.values()) == int(4096 <= n <= 2**26), "dispatch")
    return dict(n=n, sha256=actual, input=before, calls={":".join(k): v for k, v in hits.items()})


def main():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cases = (4095, 4096, 4097, 2**26, 2**26 + 1)
        data = {
            key: [compare(n, mode) for n in cases]
            for key, mode in (("normalize", True), ("color", False))
        }
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
