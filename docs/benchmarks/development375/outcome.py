"""One invocation under test and the separate Python slicing control."""

import numpy as np
from astropy.visualization import ZScaleInterval
from astropy.visualization.interval import get_data_and_mask
from PIL import Image

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development375.oracle import describe, fingerprint, pair
from docs.benchmarks.development375.tasks import SHEETS, TASKS
from examples import zscale_sheet as demo


def sliced(values, contrast):
    """A hand rewrite for these particular C-contiguous arrays and fixed sample budget."""
    z = ZScaleInterval(contrast=contrast)
    data, mask = get_data_and_mask(values)
    flat = data.reshape(-1)
    if data.dtype.kind == "f" or mask is not None:
        keep = np.isfinite(data)
        if mask is not None:
            keep &= ~mask
        if not keep.all():
            flat = data[keep]
    step = max(1, len(flat) // 1000)
    return z.get_limits(flat[::step][:1000])


def source(folder, tier, spec):
    if tier in SHEETS:
        return [folder / key for key in TASKS[tier].paths]

    def load(key):
        f = folder / f"{tier}-{key}.npy"
        a = np.asarray(np.load(f, mmap_mode="r", allow_pickle=False))
        require(type(a) is np.ndarray and not a.flags.writeable, "read-only image")
        require(describe(a) == spec[key], "input bytes")
        return a

    data = load("data")
    if spec["mask"] is not None:
        data = np.ma.array(data, mask=load("mask"), copy=False)
    return data


def action(tier, x, path, control):
    spec = TASKS[tier]
    select = sliced if control else demo.limits
    if tier in SHEETS:
        return demo.sheet(
            x, path, ext=spec.ext, contrast=spec.contrast, per_frame=spec.each, select=select
        )
    return [select(a, spec.contrast) for a in (x if spec.each else (x,))]


def projection(tier, answer, path):
    require(type(answer) is list, "limit list")
    result = dict(cuts=[pair(bound) for bound in answer])
    if tier in SHEETS:
        blob = path.read_bytes()
        with Image.open(path) as image:
            require((image.mode, image.format) == ("L", "PNG"), "decoded image")
            result.update(png=fingerprint(blob, np.asarray(image)))
        path.unlink()
    return result
