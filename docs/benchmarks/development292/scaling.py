"""Isolate packed signal prediction against vectorized NumPy on repeated Crab inputs."""

import hashlib
import json
import os
import sys
import time
import warnings
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
from astropy.utils import data, iers
from run import HERE, ORDERS, ROLES, download, sha, sources
from worker import check, statements

from rastropy import _native

# Square batches only in this scaling diagnostic. The kernel supports rectangles too.
SIZES = {"medium": (32, 16384), "large": (128, 2048), "super": (1024, 16)}
NORMS = (0.125, 0.25, 0.5, 0.75, 1.25, 1.5, 1.75, 2.0)


def numpy_counts(template, background, anchors, norm):
    result = np.empty(2 * template.size)
    signal, counts = result.reshape(2, len(anchors), -1)
    np.multiply(template.reshape(signal.shape), (norm / anchors)[:, None], out=signal)
    np.add(0.0, signal, out=signal)
    np.add(signal, background.reshape(signal.shape), out=counts)
    return result


def prepare():
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    inputs = Path(os.environ["GAMMAPY_DATA"])
    download(inputs)
    source = check(inputs)
    scope = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    # Include source assignment, response folding and the joint fit.
    with redirect_stdout(sys.stderr), warnings.catch_warnings(record=True):
        for code in statements(source)[:64]:
            exec(code, scope)
    assert scope["result_joint"].success
    spectra = scope["datasets"]
    baseline = np.stack([d.npred_signal().data.ravel() for d in spectra])
    background = np.stack([d.background.data.ravel() for d in spectra])
    assert baseline.dtype == background.dtype == np.float64
    assert baseline.shape == background.shape and baseline.shape[0] == 4
    assert np.all(baseline >= 0) and np.all(background >= 0)
    return baseline, background, float(scope["result_joint"].total_stat)


def digest(x):
    return hashlib.sha256(x.tobytes()).hexdigest()


def measure(x, b, name):
    n, calls = SIZES[name]

    def expand(a):
        return np.tile(a, (n // 4, (n + a.shape[1] - 1) // a.shape[1]))[:, :n].copy().ravel()

    args = expand(x), expand(b), np.ones(n)
    before = list(map(digest, args))
    impl = {"stock": numpy_counts, "control": numpy_counts, "current": _native.asimov_counts}
    expected = []
    for norm in NORMS:
        stock = numpy_counts(*args, norm)
        fast = _native.asimov_counts(*args, norm)
        assert fast is not None and fast.dtype == stock.dtype and fast.shape == stock.shape
        assert digest(stock) == digest(fast)
        expected.append(digest(stock))
    del stock, fast
    rounds = []
    for seq in ("ABC", *ORDERS, *ORDERS):
        samples = {}
        for letter in seq:
            role = ROLES[letter]
            evaluate = impl[role]
            cpu = time.process_time_ns()
            wall = time.perf_counter_ns()
            for j in range(calls):
                result = evaluate(*args, NORMS[j % 8])
                if result is None:
                    raise RuntimeError("Unexpected fallback")
                del result
            elapsed = time.perf_counter_ns() - wall
            process = time.process_time_ns() - cpu
            assert list(map(digest, args)) == before
            samples[role] = [elapsed, process]
        rounds.append(dict(order=seq, samples=samples))
        print(name, len(rounds), file=sys.stderr, flush=True)
    return dict(rows=n, width=n, calls=calls, inputs=before, outputs=expected, rounds=rounds)


if __name__ == "__main__":
    if not __debug__ or len(os.sched_getaffinity(0)) != 1:
        raise RuntimeError("Use assertions and a single pinned core")
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True)
    os.chdir(out)
    x, b, stat = prepare()
    report = dict(
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        affinity=sorted(os.sched_getaffinity(0)),
        python=sys.version,
        numpy=np.__version__,
        native=sha(Path(_native.__file__)),
        sources=sources(),
        script=sha(HERE / "scaling.py"),
        shape=x.shape,
        fit=stat,
        signal=digest(x),
        background=digest(b),
        tiers={name: measure(x, b, name) for name in SIZES},
    )
    (out / "scaling.json").write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
