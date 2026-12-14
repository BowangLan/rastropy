"""Reproduce exploratory native-candidate versus Astropy cosmology scans.

Run explicitly, outside a concurrent timing session:
    uv run python docs/scan_cosmology.py --preset all --output cosmology-scan.json

This probes the private 48-node Rust quadrature over candidate domains. The
public FlatwCDM wrapper intentionally delegates redshifts above 4 to Astropy;
these broader candidate scans are not public accelerated-domain claims.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import astropy
import numpy as np
import scipy
from astropy.cosmology import FlatwCDM
from scipy.special import roots_legendre

import rastropy
from rastropy import _native

PRESETS = {
    "4": {"models": 200, "maximum_redshift": 4.0},
    "6": {"models": 200, "maximum_redshift": 6.0},
    "20": {"models": 400, "maximum_redshift": 20.0},
}


def file_sha256(path):
    if path is None or not Path(path).is_file():
        return None
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def scan(preset, seed, models=None, redshifts_per_model=128):
    """Preserve the exact RNG draw order of the original exploratory commands."""
    config = PRESETS[preset]
    model_count = config["models"] if models is None else models
    rng = np.random.default_rng(seed)
    nodes, weights = roots_legendre(48)
    maximum = {"relative_discrepancy": 0.0, "case": None}
    for index in range(model_count):
        # Draw even for the first nine models, whose values are then replaced
        # by corners. Omitting those draws changes every subsequent redshift.
        om0 = rng.uniform(0.1, 1.0)
        w0 = rng.uniform(-1.5, -0.3)
        if index < 9:
            om0 = [0.1, 0.3, 1.0][index // 3]
            w0 = [-1.5, -1.0, -0.3][index % 3]
        redshifts = rng.uniform(0.0, config["maximum_redshift"], redshifts_per_model)
        reference = FlatwCDM(70, om0, w0=w0)
        integrals = _native.wcdm_interval_integrals(
            np.zeros_like(redshifts), redshifts, om0, w0, nodes, weights
        )
        actual = reference.hubble_distance.value * integrals
        expected = reference.comoving_distance(redshifts).value
        # This matches the original development commands exactly: the
        # denominator floors small distances at 1 Mpc rather than dividing by 0.
        discrepancies = np.abs(actual - expected) / np.maximum(np.abs(expected), 1.0)
        worst_index = int(np.argmax(discrepancies))
        difference = float(discrepancies[worst_index])
        if difference > maximum["relative_discrepancy"]:
            maximum = {
                "relative_discrepancy": difference,
                "case": {
                    "model_index": index,
                    "redshift_index": worst_index,
                    "Om0": float(om0),
                    "w0": float(w0),
                    "z": float(redshifts[worst_index]),
                    "native_candidate_Mpc": float(actual[worst_index]),
                    "astropy_Mpc": float(expected[worst_index]),
                    "absolute_difference_Mpc": float(
                        abs(actual[worst_index] - expected[worst_index])
                    ),
                },
            }
    return {
        "preset": preset,
        "seed": seed,
        "generator": "numpy.random.default_rng / PCG64",
        "mode": "private_native_candidate_quadrature_not_public_dispatch",
        "model_count": model_count,
        "redshifts_per_model": redshifts_per_model,
        "total_comparisons": model_count * redshifts_per_model,
        "domain": {
            "H0_km_s_Mpc": 70,
            "Tcmb0_K": 0,
            "Om0_uniform": [0.1, 1.0],
            "w0_uniform": [-1.5, -0.3],
            "redshift_uniform": [0.0, config["maximum_redshift"]],
            "first_nine_models": "Cartesian product Om0=[.1,.3,1], w0=[-1.5,-1,-.3]",
            "quadrature_nodes": 48,
        },
        "metric": "abs(candidate-reference)/max(abs(reference), 1 Mpc)",
        "maximum": maximum,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=[*PRESETS, "all"], default="4")
    parser.add_argument("--seed", type=int, default=209817)
    parser.add_argument("--models", type=int, help="Override original model count")
    parser.add_argument("--redshifts-per-model", type=int, default=128)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.models is not None and args.models <= 0:
        parser.error("--models must be positive")
    if args.redshifts_per_model <= 0:
        parser.error("--redshifts-per-model must be positive")
    repo = Path(__file__).resolve().parent.parent
    environment = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "astropy": astropy.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "rastropy": rastropy.__version__,
        "native_file": _native.__file__,
        "native_sha256": file_sha256(_native.__file__),
        "script_sha256": file_sha256(__file__),
        "uv_lock_sha256": file_sha256(repo / "uv.lock"),
        "cargo_lock_sha256": file_sha256(repo / "Cargo.lock"),
    }
    presets = list(PRESETS) if args.preset == "all" else [args.preset]
    result = {
        "schema_version": 1,
        "purpose": "empirical candidate-domain scan, not a proof or a throughput benchmark",
        "environment": environment,
        "scans": [
            scan(preset, args.seed, args.models, args.redshifts_per_model) for preset in presets
        ],
    }
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
