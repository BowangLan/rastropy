# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["rastropy[timeseries]==0.13.0"]
# ///
"""Check one local light curve against Astropy. See docs/verify-light-curve.md."""

import argparse
import hashlib
import json
import platform
import sys
import warnings
from pathlib import Path
from zipfile import BadZipFile

import astropy
import numpy as np
from astropy.stats import bayesian_blocks
from astropy.timeseries import BoxLeastSquares

BLS_FIELDS = (
    "power",
    "period",
    "depth",
    "depth_err",
    "duration",
    "transit_time",
    "depth_snr",
    "log_likelihood",
)


def load_curve(args):
    required = {"t", "y", "dy"} if args.method == "blocks" else {"t", "y", "periods", "durations"}
    with np.load(args.curve, allow_pickle=False) as data:
        keys = set(data.files)
        if keys not in (required, required | {"dy"}) or len(keys) != len(data.files):
            raise ValueError(f"expected {sorted(required)} (dy optional for bls)")
        arrays = {key: data[key] for key in keys}
    for key, value in arrays.items():
        if (
            not isinstance(value, np.ndarray)
            or value.ndim != 1
            or not value.size
            or value.dtype != np.float64
        ):
            raise ValueError(f"{key} must be a nonempty float64 vector")
        if not np.isfinite(value).all():
            raise ValueError(f"{key} must be finite")
        if key in ("dy", "periods", "durations") and not (value > 0).all():
            raise ValueError(f"{key} must be positive")
    t = arrays["t"]
    if len(t) < 2 or any(len(arrays[k]) != len(t) for k in keys & {"y", "dy"}):
        raise ValueError("supply at least two observations with matching lengths")
    if args.method == "blocks":
        if not (t[1:] > t[:-1]).all() or not 0 < args.p0 < 1:
            raise ValueError("blocks requires increasing times and 0 < p0 < 1")
    elif arrays["durations"].max() >= arrays["periods"].min() or args.oversample < 1:
        raise ValueError("durations must be shorter than all periods and oversample positive")
    return arrays


def fit(args, arrays, accelerated):
    # The two calls must never share writable inputs. Astropy may modify y.
    a = {key: value.copy() for key, value in arrays.items()}
    if args.method == "blocks":
        if accelerated:
            from rastropy.stats import bayesian_blocks as blocks
        else:
            blocks = bayesian_blocks
        return {"edges": blocks(a["t"], a["y"], a["dy"], fitness="measures", p0=args.p0)}

    model = BoxLeastSquares(a["t"], a["y"], a.get("dy"))
    options = dict(method="fast", objective=args.objective, oversample=args.oversample)
    if not accelerated:
        return model.power(a["periods"], a["durations"], **options)

    import rastropy

    with rastropy.accelerate_transit_search(workers=1) as scope:
        result = model.power(a["periods"], a["durations"], **options)
    if not scope.restored:
        raise RuntimeError("BLS binding not restored")
    return result


def compare(reference, candidate, fields):
    for key in fields:
        left, right = reference[key], candidate[key]
        if type(left) is not type(right) or left.dtype != right.dtype or left.shape != right.shape:
            return dict(status="mismatch", field=key, reason="array type, dtype or shape")
        # Check power first. Astropy leaves six other fields unwritten at a no-fit trial.
        if left.dtype != np.float64 or left.ndim != 1 or not left.size:
            raise ValueError("expected nonempty float64 output vectors")
        different = left.view(np.uint64) != right.view(np.uint64)
        if different.any():
            offset = different.argmax()
            return dict(status="mismatch", field=key, index=int(offset))
        if not np.isfinite(left).all():
            return dict(status="inconclusive", field=key, reason="nonfinite or undefined result")
    return dict(status="matched", fields=list(fields), length=len(reference[fields[0]]))


def check(args, arrays):
    # In the standalone process the reference runs before Rastropy is even imported.
    reference = fit(args, arrays, False)
    import rastropy
    from rastropy import _native

    with rastropy.capture_dispatch(details=True) as calls:
        candidate = fit(args, arrays, True)
    blocks = args.method == "blocks"
    operation = "stats.bayesian_blocks" if blocks else "BoxLeastSquares.power"
    routes = [(b, r, n) for (op, b, r), n in calls.items() if op == operation]
    if len(routes) != 1 or routes[0][2] != 1 or routes[0][0] not in ("rust", "astropy"):
        raise RuntimeError("missing or ambiguous dispatch")
    backend, reason, _ = routes[0]
    with Path(_native.__file__).open("rb") as stream:
        native = hashlib.file_digest(stream, "sha256").hexdigest()
    report = dict(
        method=args.method,
        backend=backend,
        route=reason,
        observations=len(arrays["t"]),
        platform=f"{platform.system()} {platform.machine()}",
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        rastropy=rastropy.__version__,
        native_sha256=native,
    )
    if blocks:
        report.update(p0=args.p0)
    else:
        report.update(objective=args.objective, oversample=args.oversample, weighted="dy" in arrays)
        if candidate.objective != reference.objective or reference.objective != args.objective:
            return dict(report, status="mismatch", field="objective")
    report.update(compare(reference, candidate, ("edges",) if blocks else BLS_FIELDS))
    if report["status"] == "matched" and backend == "astropy":
        report["status"] = "fallback"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    methods = parser.add_subparsers(dest="method", required=True)
    blocks = methods.add_parser("blocks", help="Gaussian Bayesian Blocks")
    blocks.add_argument("curve", type=Path, help="NPZ with t, y and dy")
    blocks.add_argument("--p0", type=float, default=0.05)
    bls = methods.add_parser("bls", help="fast BoxLeastSquares.power")
    bls.add_argument("curve", type=Path, help="NPZ with t, y, periods, durations and optional dy")
    bls.add_argument("--objective", choices=("likelihood", "snr"), default="likelihood")
    bls.add_argument("--oversample", type=int, default=10)
    args = parser.parse_args(argv)
    try:
        arrays = load_curve(args)
    except (OSError, ValueError, EOFError, BadZipFile, TypeError) as exc:
        parser.error(f"cannot read light curve: {exc}")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            report = check(args, arrays)
    except Exception as exc:
        # Keep local paths, object names and measured values out of the shareable output.
        print(f"Verification stopped: {exc}", file=sys.stderr)
        report = dict(status="error", method=args.method, reason=type(exc).__name__)
    print(json.dumps(report, indent=2, allow_nan=False))
    return {"matched": 0, "fallback": 3}.get(report["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
