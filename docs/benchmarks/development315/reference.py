"""Locate sparse cross-host changes in stock float32 data, then verify the complete bytes."""

import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.convolution import convolve_fft
from astropy.io import fits
from run import HERE, INPUT, TIERS

from docs.benchmarks.development275.schedule import host, require, sha
from examples.hi4pi_smooth import smooth

LOCAL = HERE / "stock-local.json"


def describe(array):
    # A group is ten rows. Even the weighted sum fits in int64.
    words = array.view(">u4").reshape(-1, 1500).astype("i8")
    return np.column_stack((words.sum(axis=1), words @ np.arange(1500, dtype="i8")))


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def reconcile(array, local):
    deltas = describe(array) - np.asarray(local["sums"], dtype="i8")
    restored = array.copy(order="C")
    words = restored.view(">u4").reshape(-1, 1500)
    changes = []
    for j in np.flatnonzero(deltas.any(axis=1)):
        delta, weight = map(int, deltas[j])
        require(delta and weight % delta == 0 and 0 <= weight // delta < 1500, "ambiguous changes")
        i = weight // delta
        channel, row, x = np.unravel_index(j * 1500 + i, restored.shape)
        current = int(words[j, i])
        words[j, i] = current - delta
        changes.append([int(channel), int(row), int(x), current - delta, current])
    require(digest(restored) == local["data"], "could not recover original array")
    return changes, restored


def run(source, mode):
    require(sha(source) == INPUT, "observation")
    with TemporaryDirectory() as tmp:
        dest = Path(tmp) / "smoothed.fits"
        smooth(source, dest, convolve_fft)
        require("rastropy" not in sys.modules, "unmodified stock process")
        a = fits.getdata(dest)
        require(a.dtype.str == ">f4" and a.shape == (450, 150, 150), "layout")
        if mode == "local":
            return dict(data=digest(a), file=sha(dest), sums=describe(a).tolist())
        local = json.loads(LOCAL.read_bytes())
        changes, b = reconcile(a, local)
        raw = dest.read_bytes()
        offset = raw.index(a.tobytes())
        restored = raw[:offset] + b.tobytes() + raw[offset + b.nbytes :]
        require(hashlib.sha256(restored).hexdigest() == local["file"], "FITS header or padding")
        cuts = {}
        for tier, n in TIERS.items():
            start = (450 - n) // 2
            cuts[tier] = digest(a[start : start + n])
        return dict(
            host=host(),
            file=sha(dest),
            arrays=cuts,
            changes=changes,
            local=sha(LOCAL),
            script=sha(Path(__file__)),
            source=INPUT,
        )


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2]), separators=(",", ":"), sort_keys=True))
