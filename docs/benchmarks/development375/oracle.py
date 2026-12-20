"""Build the selected words and gray pixels independently of the accelerated code."""

import json
import sys
import warnings
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development373.oracle import plane
from docs.benchmarks.development375.tasks import HERE, MEMORY, SHEETS, identity


def describe(array):
    return dict(dtype=array.dtype.str, shape=list(array.shape), sha256=digest(memoryview(array)))


def pair(values):
    require(type(values) is tuple and len(values) == 2, "limit pair")
    return [
        dict(
            type=type(v).__name__,
            dtype=np.asarray(v).dtype.str,
            bits=np.asarray(v).tobytes().hex(),
            value=float(v),
        )
        for v in values
    ]


def fingerprint(blob, pixels):
    return dict(size=len(blob), sha256=digest(blob), pixels=describe(pixels))


def build(folder, task):
    """Decode FITS words from checked card and pixel offsets."""
    for i, item in enumerate(task.paths):
        image, _, _ = plane(folder / item, task.ext, item.startswith("frames/"))
        if i == 0:
            cube = np.empty((len(task.paths), *image.shape), dtype=image.dtype)
        require(image.dtype == cube.dtype and image.shape == cube.shape[1:], "frame layout")
        cube[i] = image
    data = cube[0] if len(task.paths) == 1 else cube
    mask = None
    if task.dq:
        flags, _, _ = plane(folder / task.paths[0], 3)
        mask = flags != 0
        require(mask.shape == data.shape and mask.sum() == 481126, "ACS mask")
    return data, mask


def rank_oracle(array, mask):
    flat = array.ravel(order="C")
    good = np.isfinite(flat)
    if mask is not None:
        good[mask.reshape(-1)] = False
    n = int(good.sum())
    step = max(1, n // 1000)
    ranks = np.arange(min(n, 1000), dtype=np.int64) * step
    positions = ranks if n == flat.size else np.flatnonzero(good)[ranks]
    # Integer indexing preserves the exact byte order of the FITS words.
    words = flat[positions]
    require(len(words) == 1000 and words.dtype == array.dtype, "word count and dtype")
    spec = dict(valid=n, stride=step, positions=digest(positions.tobytes()), sample=describe(words))
    return spec, words


def canvas(data, limits):
    if data.ndim == 2:
        data = data[None]
    rows = (len(data) + 3) // 4
    columns = min(4, len(data))
    h, w = ((n + 7) // 8 for n in data.shape[1:])
    pixels = np.zeros((h * rows, w * columns), dtype=np.uint8)
    for k, (frame, bounds) in enumerate(zip(data, limits, strict=True)):
        y, x = divmod(k, 4)
        low, high = (float(b) for b in bounds)
        require(high > low, "nonconstant preview")
        # Construct the raster directly, including origin and unused final cells.
        selected = frame[0::8, 0::8].astype(float)
        scaled = np.nan_to_num((selected - low) / (high - low), nan=0.0)
        tile = np.round(np.maximum(0.0, np.minimum(1.0, scaled)) * 255.0)
        pixels[y * h : (y + 1) * h, x * w : (x + 1) * w] = np.flipud(tile)
    out = BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return fingerprint(out.getvalue(), pixels)


def prepare(folder, write):
    from astropy.visualization import ZScaleInterval

    require("rastropy" not in sys.modules, "isolated reference")
    records, answers = {}, {}
    inputs = identity(folder)
    for key, task in MEMORY.items():
        data, mask = build(folder, task)
        records[key] = dict(data=describe(data), mask=None if mask is None else describe(mask))
        values = data if task.each else (data,)
        checks, limits = [], []
        for a in values:
            record, words = rank_oracle(a, mask)
            checks.append(record)
            z = ZScaleInterval(contrast=task.contrast)
            bounds = z.get_limits(words)
            stock = z.get_limits(a if mask is None else np.ma.array(a, mask=mask, copy=False))
            require(pair(stock) == pair(bounds), f"stock selection {key}")
            limits.append(bounds)
        records[key]["ranks"] = checks
        answers[key] = dict(cuts=[pair(bounds) for bounds in limits])
        for name, group in SHEETS.items():
            if group == key:
                full = limits if task.each else limits * len(task.paths)
                answers[name] = dict(cuts=[pair(b) for b in full], png=canvas(data, full))
        if write:
            for kind, array in (("data", data), ("mask", mask)):
                if array is not None:
                    with (folder / f"{key}-{kind}.npy").open("xb") as f:
                        np.save(f, array, allow_pickle=False)
        del data, values, a, mask
    return dict(inputs=inputs, samples=records), answers


if __name__ == "__main__":
    source = Path(sys.argv[1]).resolve()
    snapshot = len(sys.argv) == 3 and sys.argv[2] == "--snapshot"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        samples, answers = prepare(source, not snapshot)
    if snapshot:
        print(json.dumps(samples, indent=2, sort_keys=True, allow_nan=False))
    else:
        require(samples == json.loads((HERE / "reference.json").read_bytes()), "pixel drift")
        with (source / "expected.json").open("xb") as f:
            f.write(canonical(answers) + b"\n")
