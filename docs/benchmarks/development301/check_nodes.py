"""Compare batched and scalar Gaussian samples before quadrature can hide differences."""

import numpy as np
from astropy.modeling.models import Gaussian1D, Gaussian2D

from docs.benchmarks.development275.schedule import require
from rastropy import _quadrature as q


def check(model, bounds, cells):
    one = len(bounds) == 1
    xs, *ys = (q._nodes(b, b[1] - b[0]) for b in bounds)
    if one:
        matrix = model(xs)
    else:
        (ys,) = ys
        row, col = np.divmod(np.arange(len(xs) * len(ys)), len(xs))
        matrix = model(xs[col, :, None], ys[row, None, :])
    require(matrix.dtype == np.float64, "sample type")
    for i in cells:
        if one:
            scalar = [model(float(x)) for x in xs[i]]
        else:
            scalar = [model(float(x), float(y)) for x in xs[col[i]] for y in ys[row[i]]]
        require(
            np.asarray(scalar, dtype=np.float64).tobytes() == matrix[i].tobytes(),
            f"node difference in cell {i} with parameters {model.parameters!r}",
        )
    return matrix[0].size * len(cells)


def run():
    require(q._SUPPORTED and q._native.short_stack_fp_supported(), "numerical runtime")
    total = 0
    for i, (amp, origin) in enumerate(((1e-20, -(10**7)), (1.0, -2), (1e20, 10**7 - 5))):
        for width in (0.01, 0.25, 1.0, 1e4):
            center = origin + 2.125
            model = Gaussian1D(amp, center, width)
            total += check(model, ((origin, origin + 5),), range(5))
            for angle in (-100.0, 0.0, 100.0):
                ellipse = Gaussian2D(amp, center, 0.42, width, 0.765, angle)
                bounds = ((origin, origin + 5), (0, 2))
                total += check(ellipse, bounds, (0, 2, 5 + i, 9))
    for n in (1, 3, 7, 8, 15, 16, 17, 255, 256, 4095, 4096):
        indices = sorted({0, 1 % n, n // 2, n - 1})
        total += check(Gaussian1D(2.3, 0.155, n / 2), ((0, n),), indices)
        if n <= 256:
            ellipse = Gaussian2D(11.23, 0.25, -0.03, n, 0.81, 0.006)
            total += check(ellipse, ((0, n), (0, 1)), indices)
    print("Batched and scalar Gaussian samples matched", total)


if __name__ == "__main__":
    run()
