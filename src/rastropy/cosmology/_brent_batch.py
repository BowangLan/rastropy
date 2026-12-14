"""Private, opt-in vectorization of SciPy's scalar Brent minimizer.

The caller must supply pure, independent objective lanes and an explicit
candidate-domain check. This module does not admit arbitrary user functions.
``None`` means the caller must run the original scalar implementation; no
partial result is suitable for a public result after that return.

The bracket and Brent arithmetic below follows ``scipy.optimize._optimize``.
It deliberately retains its constants, strict comparisons, and operation order.
Matching the algorithm does not establish bitwise parity for a different
forward evaluator; callers must separately validate their numerical domain.

Adapted from SciPy, under its BSD-3-Clause license:

Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors
   may be used to endorse or promote products derived from this software
   without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.

Additional notice from SciPy's original optimize.py:
optimize.py module by Travis E. Oliphant
You may copy and use this module as you see fit with no guarantee implied
provided you keep this notice in all copies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

_ArrayCallback = Callable[[np.ndarray], np.ndarray]
_DomainCallback = Callable[[np.ndarray], bool | np.ndarray]


@dataclass(frozen=True)
class _BrentBatchResult:
    """Per-lane fields returned by SciPy's Brent ``OptimizeResult``.

    SciPy's Brent result does not have a ``status`` field. An unsuccessful
    result is retained here for inspection, but a public caller must fall back
    whenever any lane has ``success=False`` to preserve warnings and errors.
    ``nfev`` counts logical scalar calls, excluding padding evaluations.
    """

    x: np.ndarray
    fun: np.ndarray
    nit: np.ndarray
    nfev: np.ndarray
    success: np.ndarray


class _OutsideDomain(Exception):
    """An attempted evaluation cannot safely use this vectorized path."""


class _PaddedEvaluator:
    def __init__(self, evaluate: _ArrayCallback, domain: _DomainCallback, size: int):
        self.evaluate = evaluate
        self.domain = domain
        self.error_policy = np.geterr()
        self.padding = np.zeros(size, dtype=np.float64)
        self.nfev = np.zeros(size, dtype=np.int64)

    def __call__(self, points: np.ndarray, active: np.ndarray) -> np.ndarray:
        # Converged lanes retain previously accepted points. Every forward
        # call has the original length, so small tails cannot change backend.
        padded = np.where(active, points, self.padding)
        if not np.all(np.isfinite(padded)):
            raise _OutsideDomain
        # Native forward dispatch can depend on the caller's NumPy policy.
        # Internal speculative arithmetic must not change that policy inside
        # either callback.
        with np.errstate(**self.error_policy):
            accepted = self.domain(padded)
        if not isinstance(accepted, (bool, np.bool_, np.ndarray)):
            raise _OutsideDomain
        if isinstance(accepted, np.ndarray) and (
            accepted.dtype != np.dtype(bool) or accepted.shape != padded.shape
        ):
            raise _OutsideDomain
        if not np.all(accepted):
            raise _OutsideDomain
        with np.errstate(**self.error_policy):
            values = self.evaluate(padded)
        if (
            type(values) is not np.ndarray
            or values.dtype != np.dtype(np.float64)
            or values.shape != padded.shape
            or not np.all(np.isfinite(values))
        ):
            raise _OutsideDomain
        self.padding[active] = padded[active]
        self.nfev[active] += 1
        return values


def _bracket(evaluate, size, bracket):
    """Vectorize SciPy's downhill bracket search without compacting lanes."""
    active = np.ones(size, dtype=bool)
    if bracket is not None and len(bracket) == 3:
        xa, xb, xc = (np.full(size, value, dtype=np.float64) for value in bracket)
        if bracket[0] > bracket[2]:
            xa, xc = xc, xa
        if not np.all((xa < xb) & (xb < xc)):
            raise _OutsideDomain
        fa, fb, fc = (evaluate(points, active) for points in (xa, xb, xc))
        if not np.all((fb < fa) & (fb < fc)):
            raise _OutsideDomain
        return xa, xb, xc, fa, fb, fc

    initial = (0.0, 1.0) if bracket is None else bracket
    xa, xb = (np.full(size, value, dtype=np.float64) for value in initial)
    fa = evaluate(xa, active)
    fb = evaluate(xb, active)
    swap = fa < fb
    xa[swap], xb[swap] = xb[swap], xa[swap]
    fa[swap], fb[swap] = fb[swap], fa[swap]
    xc = xb + 1.618034 * (xb - xa)
    fc = evaluate(xc, active)
    iterations = np.zeros(size, dtype=np.int64)
    active = fc < fb
    while np.any(active):
        # This intentionally uses > rather than >=, as scipy.bracket does.
        if np.any(iterations[active] > 1000):
            raise _OutsideDomain
        iterations[active] += 1
        tmp1 = (xb - xa) * (fb - fc)
        tmp2 = (xb - xc) * (fb - fa)
        val = tmp2 - tmp1
        denom = np.where(np.abs(val) < 1e-21, 2.0 * 1e-21, 2.0 * val)
        w = xb - ((xb - xc) * tmp2 - (xb - xa) * tmp1) / denom
        wlim = xb + 110.0 * (xc - xb)

        inside = active & ((w - xc) * (xb - w) > 0.0)
        limit = active & ~inside & ((w - wlim) * (wlim - xc) >= 0.0)
        beyond = active & ~inside & ~limit & ((w - wlim) * (xc - w) > 0.0)
        golden = active & ~inside & ~limit & ~beyond
        w[limit] = wlim[limit]
        w[golden] = xc[golden] + 1.618034 * (xc[golden] - xb[golden])
        fw = evaluate(w, active)

        # The first branch has two early exits from the bracket loop.
        done_left = inside & (fw < fc)
        done_right = inside & ~done_left & (fw > fb)
        xa[done_left] = xb[done_left]
        xb[done_left] = w[done_left]
        fa[done_left] = fb[done_left]
        fb[done_left] = fw[done_left]
        xc[done_right] = w[done_right]
        fc[done_right] = fw[done_right]

        extra_inside = inside & ~done_left & ~done_right
        extra_beyond = beyond & (fw < fc)
        xb[extra_beyond] = xc[extra_beyond]
        xc[extra_beyond] = w[extra_beyond]
        fb[extra_beyond] = fc[extra_beyond]
        fc[extra_beyond] = fw[extra_beyond]
        extra = extra_inside | extra_beyond
        if np.any(extra):
            w[extra] = xc[extra] + 1.618034 * (xc[extra] - xb[extra])
            extra_values = evaluate(w, extra)
            fw[extra] = extra_values[extra]

        shift = active & ~done_left & ~done_right
        xa[shift] = xb[shift]
        xb[shift] = xc[shift]
        xc[shift] = w[shift]
        fa[shift] = fb[shift]
        fb[shift] = fc[shift]
        fc[shift] = fw[shift]
        active = shift & (fc < fb)

    valid_values = ((fb < fc) & (fb <= fa)) | ((fb < fa) & (fb <= fc))
    valid_order = ((xa < xb) & (xb < xc)) | ((xc < xb) & (xb < xa))
    if not np.all(valid_values & valid_order):
        raise _OutsideDomain
    return xa, xb, xc, fa, fb, fc


def _minimize_scalar_brent_batch(
    evaluate: _ArrayCallback,
    size: int,
    *,
    domain: _DomainCallback,
    xtol: float = 1.48e-8,
    maxiter: int = 500,
    bracket: tuple[float, ...] | None = None,
) -> _BrentBatchResult | None:
    """Run independent SciPy-compatible Brent lanes with vector evaluations.

    ``evaluate`` and ``domain`` must have no side effects. Padding means a
    completed lane can be evaluated repeatedly, and a failed attempt can be
    discarded before the caller runs the reference implementation. The domain
    callback must explicitly opt in to *every* full-size candidate vector; it
    returns either a boolean or a same-shape boolean array. In particular the
    default bracket begins at 0 and 1 and may expand outside that interval.

    The objective must return a plain, finite float64 ndarray of length
    ``size``. The caller is responsible for constructing the scalar reference
    objective, including its out-of-bounds penalties. Invalid controls,
    rejected candidates, invalid brackets, and nonfinite results return
    ``None``. Callback exceptions propagate to avoid hiding programming errors.
    Maximum-iteration results retain ``success=False`` and require reference
    fallback before exposing public warnings, exceptions, or results.
    """
    if (
        type(size) is not int
        or size <= 0
        or type(maxiter) is not int
        or maxiter < 0
        or type(xtol) not in (float, int, np.float64)
        or not np.isfinite(xtol)
        or xtol < 0
        or not callable(domain)
        or not callable(evaluate)
    ):
        return None
    if bracket is not None and (
        type(bracket) is not tuple
        or len(bracket) not in (2, 3)
        or any(type(value) not in (float, int, np.float64) for value in bracket)
        or not np.all(np.isfinite(bracket))
    ):
        return None
    padded_evaluate = _PaddedEvaluator(evaluate, domain, size)
    # Unsupported arithmetic must not add warnings before reference fallback.
    with np.errstate(all="ignore"):
        try:
            xa, xb, xc, _, fb, _ = _bracket(padded_evaluate, size, bracket)
            return _iterate(padded_evaluate, xa, xb, xc, fb, xtol, maxiter)
        except _OutsideDomain:
            return None


def _iterate(evaluate, xa, xb, xc, fb, xtol, maxiter):
    size = xb.size
    x, w, v = xb.copy(), xb.copy(), xb.copy()
    fx, fw, fv = fb.copy(), fb.copy(), fb.copy()
    a, b = np.minimum(xa, xc), np.maximum(xa, xc)
    deltax = np.zeros(size, dtype=np.float64)
    rat = np.zeros(size, dtype=np.float64)
    iterations = np.zeros(size, dtype=np.int64)
    active = np.ones(size, dtype=bool)
    for _ in range(maxiter):
        tol1 = xtol * np.abs(x) + 1.0e-11
        tol2 = 2.0 * tol1
        xmid = 0.5 * (a + b)
        active &= ~(np.abs(x - xmid) < (tol2 - 0.5 * (b - a)))
        if not np.any(active):
            break

        golden = active & (np.abs(deltax) <= tol1)
        parabolic = active & ~golden
        if np.any(parabolic):
            i = parabolic
            tmp1 = (x[i] - w[i]) * (fx[i] - fv[i])
            tmp2 = (x[i] - v[i]) * (fx[i] - fw[i])
            p = (x[i] - v[i]) * tmp2 - (x[i] - w[i]) * tmp1
            tmp2 = 2.0 * (tmp2 - tmp1)
            p = np.where(tmp2 > 0.0, -p, p)
            tmp2 = np.abs(tmp2)
            dx_temp = deltax[i].copy()
            deltax[i] = rat[i]
            useful = (
                (p > tmp2 * (a[i] - x[i]))
                & (p < tmp2 * (b[i] - x[i]))
                & (np.abs(p) < np.abs(0.5 * tmp2 * dx_temp))
            )
            indices = np.flatnonzero(i)
            accepted = indices[useful]
            rat[accepted] = p[useful] * 1.0 / tmp2[useful]
            u = x[accepted] + rat[accepted]
            near_bound = ((u - a[accepted]) < tol2[accepted]) | ((b[accepted] - u) < tol2[accepted])
            near = accepted[near_bound]
            rat[near] = np.where(xmid[near] - x[near] >= 0, tol1[near], -tol1[near])
            golden[indices[~useful]] = True
        deltax[golden] = np.where(x[golden] >= xmid[golden], a[golden], b[golden]) - x[golden]
        rat[golden] = 0.3819660 * deltax[golden]
        u = x + rat
        minimum_step = active & (np.abs(rat) < tol1)
        u[minimum_step] = np.where(
            rat[minimum_step] >= 0,
            x[minimum_step] + tol1[minimum_step],
            x[minimum_step] - tol1[minimum_step],
        )
        fu = evaluate(u, active)
        worse = active & (fu > fx)
        a[worse & (u < x)] = u[worse & (u < x)]
        b[worse & (u >= x)] = u[worse & (u >= x)]
        replace_w = worse & ((fu <= fw) | (w == x))
        replace_v = worse & ~replace_w & ((fu <= fv) | (v == x) | (v == w))
        v[replace_w] = w[replace_w]
        w[replace_w] = u[replace_w]
        fv[replace_w] = fw[replace_w]
        fw[replace_w] = fu[replace_w]
        v[replace_v] = u[replace_v]
        fv[replace_v] = fu[replace_v]

        better = active & ~worse
        a[better & (u >= x)] = x[better & (u >= x)]
        b[better & (u < x)] = x[better & (u < x)]
        v[better] = w[better]
        w[better] = x[better]
        x[better] = u[better]
        fv[better] = fw[better]
        fw[better] = fx[better]
        fx[better] = fu[better]
        iterations[active] += 1

    return _BrentBatchResult(
        x=x,
        fun=fx,
        nit=iterations,
        nfev=evaluate.nfev.copy(),
        success=iterations < maxiter,
    )
