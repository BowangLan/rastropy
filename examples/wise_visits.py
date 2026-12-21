"""Reuse identical WISE photometry on another machine or with another solver.

Use the FITS input format of examples.infrared_search. The archive contains
measurements, source IDs and offsets. It contains no reference dates or fits.
Use only trusted local files. Exchange the SHA-256 with the archive.
"""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from examples import infrared_search as survey


def validate(v):
    """Check the layout and numeric ranges expected by the two-band detector."""
    for key, a in v._asdict().items():
        dtype = np.float64 if key in ("times", "flux", "errors") else np.int64
        if a.dtype != dtype or not a.flags.c_contiguous:
            raise ValueError(f"invalid representation for {key}")
    n, m = v.parents.size, v.times.size
    if not n or v.parents.shape != (n,) or np.any(v.parents[1:] <= v.parents[:-1]):
        raise ValueError("expected unique sorted source IDs")
    if (
        v.offsets.shape != (n + 1,)
        or v.offsets[0] != 0
        or v.offsets[-1] != m
        or np.any(v.offsets[1:] < v.offsets[:-1])
    ):
        raise ValueError("invalid visit offsets")
    if v.times.shape != (m,) or not np.all((v.times >= 0) & (v.times < survey.END_MJD)):
        raise ValueError("invalid visit dates")
    owners = np.repeat(v.parents, np.diff(v.offsets))
    if np.any(np.diff(v.times)[owners[1:] == owners[:-1]] <= survey.MAX_GAP):
        raise ValueError("unordered or overlapping visits")
    if v.counts.shape != (m,) or np.any(v.counts < 3):
        raise ValueError("fewer than three exposures in a visit")
    for a in (v.flux, v.errors):
        if a.shape != (2, m) or not np.all(np.isfinite(a) & (a > 0)):
            raise ValueError("expected finite positive W1 and W2 fluxes and errors")


def pack(exposures, visits):
    v, _ = survey.prepare(*survey.read(exposures))
    validate(v)
    with visits.open("xb") as f:
        np.savez_compressed(f, **v._asdict())
    with visits.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(visits, expected=None):
    """When a checksum was supplied verify those bytes before reading arrays."""
    with visits.open("rb") as f:
        if expected is not None:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("WISE visit file SHA-256 mismatch")
            f.seek(0)
        arrays = np.load(f, allow_pickle=False)
        if not isinstance(arrays, np.lib.npyio.NpzFile):
            raise ValueError("expected a WISE visit archive")
        with arrays:
            if sorted(arrays.files) != sorted(survey.Visits._fields):
                raise ValueError("unexpected visit fields")
            v = survey.Visits(*(arrays[k] for k in survey.Visits._fields))
    validate(v)
    # Restore the same owning arrays as the FITS preparation step.
    return survey.Visits(*(a.copy() for a in v))


def run(visits, output, *, expected=None, rust=False):
    v = load(visits, expected)
    if rust:
        import rastropy as rt
        from rastropy.stats import bayesian_blocks

        with rt.capture_dispatch(details=True) as calls:
            fitted = survey.fit(v, bayesian_blocks)
        for (_, implementation, reason), count in sorted(calls.items()):
            print(implementation, reason, count)
    else:
        fitted = survey.fit(v)
    choices, _ = survey.detect(v, fitted)
    survey.save(output, choices)
    print(f"{len(choices)} sources, {sum(p.peak is not None for p in choices)} candidates")
    return choices


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(required=True, dest="action")
    build = actions.add_parser("pack", help="create a visit file from WISE exposures")
    build.add_argument("exposures", type=Path)
    build.add_argument("visits", type=Path)
    detect = actions.add_parser("fit", help="produce a new candidate CSV from the visit file")
    detect.add_argument("visits", type=Path)
    detect.add_argument("output", type=Path)
    detect.add_argument("--sha256", help="expected SHA-256 of the visit file")
    detect.add_argument("--rust", action="store_true", help="use and report Rastropy dispatch")
    opt = cli.parse_args()
    if opt.action == "pack":
        print(pack(opt.exposures, opt.visits))
    else:
        run(opt.visits, opt.output, expected=opt.sha256, rust=opt.rust)
