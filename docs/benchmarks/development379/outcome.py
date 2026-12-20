"""Check all values, units, object layouts and input state outside each timed visit."""

from pathlib import Path

import numpy as np
from astropy import units as u

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development379.tasks import (
    BIG,
    CASES,
    DR12,
    LITERALS,
    UNITS,
    field,
    literals,
)


def arguments(tier, args):
    (arg,) = args
    n = CASES[tier].size
    if tier == "catalog":
        require(arg == Path(DR12.filename), "input file")
        return str(arg)
    require(len(arg) == n, "input length")
    if tier in LITERALS:
        require(arg == literals() * (n // 38), "literal forms")
        return digest(
            canonical(
                [
                    [form, type(v).__name__, v, type(unit).__name__, str(unit)]
                    for form, v, unit in arg
                ]
            )
        )
    if tier == "collect":
        data = validate(arg, n, (), np.dtype("f8"), u.deg)
    else:
        if isinstance(arg, list):
            kind = bool if tier == "flags" else float
            require(all(type(v) is kind for v in arg), "list types")
        else:
            require(type(arg) is np.ndarray and arg.flags.owndata and arg.flags.writeable, "array")
        data = np.asarray(arg)
    raw = field(Path("."), tier)
    require((data.dtype, data.shape) == (raw.dtype, raw.shape), "input layout")
    require(data.tobytes() == raw.tobytes(), "independent input")
    return [
        type(arg).__name__,
        data.dtype.str,
        list(data.shape),
        list(data.strides),
        digest(data.tobytes()),
    ]


def validate(rows, count, shape, dtype, unit, stack=False):
    require(type(rows) is list and len(rows) == count, "output container")
    strides = (dtype.itemsize,) if shape else ()
    buf = bytearray()
    owners = set()
    for i, q in enumerate(rows):
        if (
            type(q) is not u.Quantity
            or q.dtype != dtype
            or q.shape != shape
            or q.strides != strides
            or q.flags.num != 1283
            or q.__dict__.keys() != {"_unit"}
        ):
            raise ValueError("Quantity layout")
        if type(unit) is list:
            target, exact = unit[i % 38]
            if exact:
                require(q.unit is target, "named unit identity")
            else:
                require(
                    type(q.unit) is type(target)
                    and q.unit == target
                    and str(q.unit) == str(target),
                    "compound unit",
                )
        else:
            require(q.unit is unit, "unit identity")
        base = q.base
        if stack:
            require(
                type(base) is u.Quantity
                and base.unit is unit
                and base.shape == shape
                and base.strides == strides
                and base.dtype == dtype
                and base.flags.num == 1283
                and base.__dict__.keys() == {"_unit"},
                "collection view",
            )
            base = base.base
        if (
            type(base) is not np.ndarray
            or base.base is not None
            or base.flags.num != 1287
            or base.dtype != dtype
            or base.shape != shape
            or base.strides != strides
        ):
            raise ValueError("owned base")
        owners.add(id(base))
        buf.extend(base.tobytes())
    require(len(owners) == count, "shared backing array")
    return np.frombuffer(buf, dtype).reshape((count,) + shape)


def outcome(tier, args, before, result, text, notes):
    require(not text and not notes, "stdout or warnings")
    require(arguments(tier, args) == before, "changed inputs")
    n = CASES[tier].size
    if tier in LITERALS:
        sites = literals()
        values = np.array([v for _, v, _ in sites] * (n // 38), dtype="f8")
        unit = []
        for _, _, spec in sites:
            target = u.one if spec is None else u.Unit(spec)
            unit.append((target, target is u.one or type(target) is not u.CompositeUnit))
        units = [str(t) for t, _ in unit]
    else:
        values = field(Path("."), tier)
        if tier == "epochs":
            values = values.astype("f8")
        unit = UNITS.get(tier, u.deg)
        units = [str(unit)]
    if tier in BIG:
        data = validate([result], 1, values.shape, values.dtype, unit, tier != "column")[0]
        if tier == "column":
            require(not np.shares_memory(args[0], result), "array alias")
        elif tier == "collect":
            require(all(q.base is not result.base.base for q in args[0]), "collection alias")
    else:
        data = validate(result, n, values.shape[1:], values.dtype, unit)
    require(data.tobytes() == values.tobytes(), "independent output")
    return dict(
        before=before,
        count=1 if tier in BIG else n,
        shape=list(data.shape),
        dtype=data.dtype.str,
        units=units,
        data=digest(data.tobytes()),
        storage="stack" if tier in ("collect", "packed") else "direct",
        warnings=[],
        stdout=text,
    )
