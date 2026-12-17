"""Independent NumPy comparison for integer peaks and clipped 7 by 7 windows."""

import numpy as np

from docs.benchmarks.development275.schedule import require


def centers(data, x, y):
    h, w = data.shape
    x0, y0 = x.astype(int), y.astype(int)
    require(np.array_equal(x0, x) and np.array_equal(y0, y), "integer peaks")
    left, top = np.maximum(0, x0 - 3), np.maximum(0, y0 - 3)
    widths, heights = np.minimum(w, x0 + 4) - left, np.minimum(h, y0 + 4) - top
    key = 8 * heights + widths
    out = np.empty((len(x), 2))
    for k in np.unique(key):
        rows = np.flatnonzero(key == k)
        dy, dx = np.indices(divmod(int(k), 8)).reshape(2, -1)
        for start in range(0, len(rows), 4096):
            group = rows[start : start + 4096]
            a = data[top[group, None] + dy, left[group, None] + dx]
            total = a.sum(axis=1)
            for i, (coord, shift) in enumerate(((dx, left), (dy, top))):
                v = np.full(len(total), np.nan)
                np.divide((a * coord).sum(axis=1), total, out=v, where=np.abs(total) >= 1e-30)
                out[group, i] = v + shift[group]
    return out[:, 0], out[:, 1]
