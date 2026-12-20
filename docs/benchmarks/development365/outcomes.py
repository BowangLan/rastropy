"""Observable coordinate storage, frame state and ERFA warnings, outside the timers."""

from collections import Counter

import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import SphericalDifferential, SphericalRepresentation

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest

PAIR = (SphericalRepresentation, SphericalDifferential)


def typ(t):
    return t.__module__ + "." + t.__qualname__


def sha(x):
    return digest(canonical(x))


def quantity(q):
    v = q
    layout = []
    while v is not None:
        require(isinstance(v, np.ndarray) and v.flags.c_contiguous, "ordinary vector")
        layout.append(
            [
                typ(type(v)),
                str(getattr(v, "unit", None)),
                v.dtype.str,
                v.shape,
                v.strides,
                v.flags.num,
                list(getattr(v, "__dict__", {})),
            ]
        )
        v = v.base
    wrap = getattr(q, "wrap_angle", None)
    return [
        layout,
        None if wrap is None else (typ(type(wrap)), str(wrap.unit), float(wrap.value)),
        digest(np.asarray(q)),
    ]


def components(rep):
    return [getattr(rep, k) for k in rep.components]


def fields(rep):
    return [*components(rep), *components(rep.differentials["s"])]


def detail(rep):
    return [
        typ(type(rep)),
        list(vars(rep)),
        [(key, quantity(getattr(rep, key))) for key in rep.components],
        [(key, detail(d)) for key, d in getattr(rep, "differentials", {}).items()],
    ]


def state(c):
    epoch = c.obstime
    cache = c.frame.cache
    return sha(
        [
            typ(type(c)),
            typ(type(c.frame)),
            list(vars(c)),
            list(vars(c.frame)),
            sorted(c._extra_frameattr_names),
            typ(c.representation_type),
            typ(c.differential_type),
            detail(c.data),
            list(cache),
            [(k, v is c.data, detail(v)) for k, v in cache["representation"].items()],
            [epoch.scale, epoch.format, epoch.precision, epoch.jd1, epoch.jd2],
        ]
    )


def public(c):
    return c.ra, c.dec, c.pm_ra_cosdec, c.pm_dec, c.radial_velocity


def observations(source, intermediate, moved, notes):
    require(
        type(intermediate) is PAIR[0] and type(intermediate.differentials["s"]) is PAIR[1],
        "basis classes",
    )
    before = state(moved)
    exposed = public(moved)
    require(
        exposed[0].unit is u.deg and exposed[1].unit is u.deg and moved.obstime.jyear == 2025.0,
        "result",
    )
    require(len(notes) == 1 and notes[0].category is erfa.ErfaWarning, "warning category and count")
    return sha(
        [
            state(source),
            detail(intermediate),
            before,
            [quantity(q) for q in exposed],
            state(moved),
            [[typ(w.category), str(w.message)] for w in notes],
        ]
    )


def warning(status):
    counts = Counter(map(int, status))
    require(set(counts) <= {1, 5} and counts[1] > 0, f"unexpected pmsafe status {counts}")
    message = f'ERFA function "pmsafe" yielded {counts[1]} of "distance overridden (Note 6)"'
    if counts[5]:
        message += f', {counts[5]} of "binary logical OR of the above warnings"'
    return [counts[1], counts[5]], message


def stamps(arrays):
    return [digest(np.asarray(x)) for x in arrays]
