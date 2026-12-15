"""Enumerate one finite input grid with the same field projections as the unit tests."""

import hashlib
import json
import os
import runpy
from collections import Counter
from fractions import Fraction
from itertools import product

import astropy.units as u
from astropy.cosmology import units as cu

import rastropy as r

convert = runpy.run_path("tests/test_unit_system.py")["convert"]
NUMERATORS = ("km", "kpc", "solMass", "solLum", "yr", "eV", "erg", "uG")
DENOMINATORS = ("s", "Hz", "cm", "kg", "Mpc")
POWERS = (1, 2, -0.5, Fraction(6, 5))
SCALES = (1.0, 2.0, float.fromhex("0x1.0000000000001p+1"))


def observe(name, a, b, power, scale):
    unit = u.CompositeUnit(scale, [getattr(u, a), getattr(u, b)], [power, -1])
    return convert(unit, name)


def check():
    counts = Counter()
    digest = hashlib.sha256()
    for redshift, system, power in product((False, True), ("si", "cgs"), POWERS):
        cases = list(product(NUMERATORS, DENOMINATORS, [power], SCALES))
        with u.set_enabled_equivalencies(cu.dimensionless_redshift() if redshift else []):
            reference = [observe(system, *args) for args in cases]
            with r.reuse_unit_systems() as scope:
                for i in [*range(len(cases)), *reversed(range(len(cases)))]:
                    result = observe(system, *cases[i])
                    if result != reference[i]:
                        raise ValueError((redshift, system, cases[i]))
                    counts["comparisons"] += 1
            s = scope.snapshot()
            if s["active"] or not s["restored"] or s["entries"]:
                raise ValueError(s)
            for k in ("searches", "hits", "fallbacks"):
                counts[k] += s[k]
            for case, row in zip(cases, reference, strict=True):
                outcome = row[1]
                status = outcome[0].__name__ if len(outcome) == 2 else "converted"
                counts[status] += 1
                digest.update(repr((redshift, system, case, status)).encode() + b"\n")
    if counts["hits"] == 0 or counts["comparisons"] != 3840:
        raise ValueError(counts)
    return dict(
        hash_seed=os.environ["PYTHONHASHSEED"],
        counts=counts,
        cases_and_status_sha256=digest.hexdigest(),
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
