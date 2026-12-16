"""Check the scalar model over exponent boundaries and the density kernel on a grid."""

import hashlib
import json
import math
import struct
import warnings
from collections import Counter

import astropy
import numpy as np
from astropy.cosmology import FlatLambdaCDM as Model
from astropy.cosmology._src.flrw import base

import rastropy
from rastropy import _native


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def probes():
    # Every integral H0 followed by exponent boundaries and their neighbors.
    hubble = list(range(1, 201))
    for h in [2.0**i for i in range(8)] + [200.0]:
        for x in (math.nextafter(h, 0.0), h, math.nextafter(h, math.inf)):
            if 1 <= x <= 200:
                hubble.append(x)
    # Include both zeros and the neighbors of every power of two from
    # the least positive subnormal to the greatest eligible power.
    matter = [-0.0, 0]
    for i in range(-1074, 2):
        m = 2.0**i
        matter.extend([math.nextafter(m, 0.0), m, math.nextafter(m, math.inf)])
    matter.pop()  # immediately above 2
    for i, m in enumerate(matter):
        h = hubble[i % len(hubble)]
        yield (h, m) if i % 2 == 0 else (np.float64(h), np.float64(m))


def observe(constructor, h, m):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        c = constructor(h, m)
        quantities = (c.H0, c.critical_density0, c.Tcmb0)
        fields = tuple((k, type(v)) for k, v in vars(c).items())
        methods = (c._age, c._lookback_time, c._comoving_distance_z1z2)
        values = struct.pack("<6d", h, m, c.H0.value, c.Om0, c.Ode0, c.critical_density0.value)
        require(all(f.__self__ is c for f in methods), "foreign bound method")
        require(c._inv_efunc_scalar_args[0] is c.Om0, "matter alias")
        require(c._inv_efunc_scalar_args[1] is c.Ode0, "dark energy alias")
        state = (
            values,
            fields,
            c._inv_efunc_scalar,
            tuple(f.__func__ for f in methods),
            tuple(
                (x.dtype, x.flags.num, x.strides, np.asarray(x).tobytes(), x.unit)
                for x in quantities
            ),
            repr(c),
        )
    return state, [(w.category, str(w.message)) for w in seen]


def models():
    digest = hashlib.sha256()
    original = Model.__init__

    def reference(h, m):
        instance = object.__new__(Model)
        original(instance, h, m)
        return instance

    with rastropy.capture_dispatch() as calls, rastropy.accelerate_flat_models():
        Model(70.0, 0.3)
        for i, (h, m) in enumerate(probes(), 1):
            expected = observe(reference, h, m)
            actual = observe(Model, h, m)
            require(expected == actual, (h, m))
            digest.update(actual[0][0])
    op = "cosmology.FlatLambdaCDM.__init__"
    require(
        calls == Counter({(op, "astropy", "first model"): 1, (op, "rust", "flat model"): i}),
        "dispatch count",
    )
    require(Model.__init__ is original, "restoration")
    return dict(models=i, scalar_sha256=digest.hexdigest())


def kernel():
    # Each 16-bit significand prefix of H0 gets eight seeded low-bit
    # patterns for each allowed exponent, restricted to the eligible interval.
    rng = np.random.default_rng(280)
    prefix = np.arange(65536, dtype=np.uint64) << 36
    digest = hashlib.sha256()
    total = 0
    empty = {}
    for e in range(8):
        for _ in range(8):
            bits = prefix | ((e + 1023) << 52) | rng.integers(1 << 36, size=len(prefix), dtype="u8")
            h = bits.view(np.float64)
            h = h[h <= 200]
            q = h * Model.H0.unit
            expected = (3 * q**2 / (8 * base.pi * base.const.G)).cgs.value
            # Isolate the Rust arithmetic with two trivially equal namespaces.
            actual = np.fromiter(
                (_native.flat_model_terms(x, 0.3, empty, empty)[0] for x in h), "f8", count=len(h)
            )
            require(actual.tobytes() == expected.tobytes(), ("vector density", e))
            digest.update(h.astype("<f8").tobytes())
            digest.update(actual.astype("<f8").tobytes())
            total += len(h)
    return dict(densities=total, vector_sha256=digest.hexdigest())


if __name__ == "__main__":
    result = dict(astropy=astropy.__version__, numpy=np.__version__, **kernel(), **models())
    print(json.dumps(result, sort_keys=True))
