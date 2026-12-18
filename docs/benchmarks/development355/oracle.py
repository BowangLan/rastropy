"""Check both objectives and independently reconstruct selected dense phase grids."""

import hashlib
import json
import math
import sys
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import methods

import rastropy
from benchmarks import transit_survey as field
from docs.benchmarks.development275.schedule import require, sha
from examples import short_transits as candidates
from rastropy import _native

HERE = Path(__file__).resolve().parent


def dense(t, y, weights, p, widths, step):
    """Enumerate all integer starts in duration order, including empty phase bins."""
    wrap = math.ceil(p / step)
    n = wrap + 11
    indices = np.trunc((t - p * np.floor(t / p)) / step).astype(int) + 1
    require(indices.min() >= 1 and indices.max() < n and wrap > 10, "phase domain")
    values = np.zeros((2, n), dtype="f8")
    terms = np.stack([y * weights, weights])
    totals = np.cumsum(terms, axis=1)[:, -1]
    for dst, src in zip(values, terms, strict=True):
        np.add.at(dst, indices, src)
    values[:, wrap : wrap + 10] = values[:, 1:11]
    prefixes = np.cumsum(values, axis=1)
    winning = {True: None, False: None}
    for width in widths:
        yy, w = prefixes[:, width:] - prefixes[:, :-width]
        outside = totals[1] - w
        eps = np.finfo(float).eps
        possible = np.flatnonzero((w >= eps) & (outside >= eps))
        if not len(possible):
            continue
        inside = yy[possible] / w[possible]
        other = (totals[0] - yy[possible]) / outside[possible]
        depth = other - inside
        err = np.sqrt(1.0 / w[possible] + 1.0 / outside[possible])
        likelihood = 0.5 * w[possible] * depth * depth
        snr = depth / err
        for kind, scores in [(True, likelihood), (False, snr)]:
            eligible = np.where(other >= inside, scores, -np.inf)
            k = int(np.argmax(eligible))
            if not math.isfinite(eligible[k]):
                continue
            duration = width * step
            phase = math.fmod(int(possible[k]) * step + 0.5 * duration, p)
            row = scores[k], depth[k], err[k], duration, phase, snr[k], likelihood[k]
            if winning[kind] is None or row[0] > winning[kind][0]:
                winning[kind] = row
    return winning, sum(n - width for width in widths)


def check(path, name, survey):
    prior = HERE.parent / "development283"
    curves = candidates.read_curves(path)
    data = json.loads((prior / f"{name}.json").read_bytes())[name]
    expected = data["series"]["super"][0]
    before = field.input_state(curves)
    require(before == expected["input"], "wrong input, order or target count")
    periods, durations = survey.grid()
    periods = periods.to_value("day")
    durations = durations.to_value("day")
    step = float(durations.min()) / 10
    widths = [math.floor(d / step + 0.5) for d in durations]
    digest = hashlib.sha256()
    windows = trials = checks = 0
    original = methods.bls_impl
    for key, (times, mag, sigma) in curves:
        flux = 10.0 ** (-0.4 * (mag - np.median(mag)))
        err = flux * (np.log(10.0) * 0.4) * sigma
        t, y, w = times - times.min(), flux - np.median(flux), 1.0 / err**2
        result = {}
        selected = set(np.linspace(0, len(periods) - 1, 12, dtype=int).tolist())
        for objective in (True, False):
            args = t, y, w, periods, durations, 10, objective
            ref = original(*args)
            with rastropy.accelerate_transit_search(workers=1) as scope:
                got = methods.bls_impl(*args)
            require(scope.accepted == 1 and scope.declined == 0, "fallback")
            require(scope.restored and methods.bls_impl is original, "restoration")
            for a, b in zip(got, ref, strict=True):
                require(a.tobytes() == b.tobytes(), f"stock mismatch {key} {objective}")
                digest.update(a.tobytes())
            result[objective] = got
            selected.add(int(np.argmax(got[0])))
            trials += len(periods)
        for j in sorted(selected):
            rows, cost = dense(t, y, w, float(periods[j]), widths, step)
            windows += cost
            for objective, row in rows.items():
                actual = np.array([a[j] for a in result[objective]])
                require(np.array(row).tobytes() == actual.tobytes(), f"oracle mismatch {key} {j}")
                checks += 1
    require(before == field.input_state(curves), "mutated photometry")
    return dict(
        input=before,
        targets=len(curves),
        trials=trials,
        checked=checks,
        windows=windows,
        output=digest.hexdigest(),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                versions=[sys.version.split()[0], astropy.__version__, np.__version__],
                native=sha(Path(_native.__file__)),
                script=sha(Path(__file__)),
                ztf=check(Path(sys.argv[1]), "ztf", field),
                holdout=check(Path(sys.argv[2]), "holdout", candidates),
            ),
            indent=2,
        )
    )
