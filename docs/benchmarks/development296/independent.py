"""Decode the unsigned FITS storage and reconstruct display limits by full sorting."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from study import FRAMES, inputs, require, sha


def load(path, name):
    require(sha(path) == FRAMES[name], "frame")
    # The 24 files have one uncompressed signed 16-bit primary HDU.
    raw = path.read_bytes()
    cards = {}
    for i in range(0, 16 * 2880, 80):
        card = raw[i : i + 80].decode("ascii")
        if card[:8].strip() == "END":
            offset = (i // 2880 + 1) * 2880
            break
        if card[8:10] == "= ":
            cards[card[:8].strip()] = card[10:].split("/")[0].strip()
    else:
        raise ValueError("missing END")
    expected = dict(BITPIX=16, NAXIS=2, NAXIS1=2080, NAXIS2=4128, BZERO=32768)
    require(
        all(float(cards[k]) == v for k, v in expected.items())
        and float(cards.get("BSCALE", "1")) == 1
        and "BLANK" not in cards,
        "storage",
    )
    signed = np.frombuffer(raw, dtype=">i2", offset=offset, count=4128 * 2080)
    return signed.astype(np.int32).reshape(4128, 2080) + 32768


def preview(image, correct):
    if correct:
        # For 32 overscan samples the median is the mean of ranks 15 and 16.
        sorted_edge = np.sort(image[:, -32:], axis=1)
        twice = (2 * image[:, :-32] - sorted_edge[:, 15:16]) - sorted_edge[:, 16:17]
        image = twice * 0.5
    ordered = np.sort(image, axis=None)
    results = []
    for fract in [0.005, 0.995]:
        h = fract * (ordered.size - 1)
        index = int(h)
        left, right = map(float, ordered[index : index + 2])
        weight = h - index
        results.append(
            left + (right - left) * weight
            if weight < 0.5
            else right - (right - left) * (1 - weight)
        )
    lo, hi = results
    require(lo < hi, "collapsed interval")
    tile = image[::8, ::8][::-1].astype(np.float64)
    scaled = np.minimum(1.0, np.maximum(0.0, (tile - lo) / (hi - lo)))
    return results, np.rint(255 * np.sqrt(scaled)).astype(np.uint8)


def main(folder):
    records = {}
    for name in FRAMES:
        data = load(folder / name, name)
        records[name, False] = preview(data, False)
        if name in inputs("overscan"):
            records[name, True] = preview(data, True)
    out = {}
    for task in ("medium", "large", "super", "overscan"):
        cuts, tiles = zip(*(records[path, task == "overscan"] for path in inputs(task)))
        ncols = min(4, len(tiles))
        result = np.block([list(tiles[i : i + ncols]) for i in range(0, len(tiles), ncols)])
        out[task] = dict(
            cuts=cuts,
            pixels=hashlib.sha256(result.tobytes()).hexdigest(),
            dimensions=list(result.shape[::-1]),
        )
    print(json.dumps(out, allow_nan=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
