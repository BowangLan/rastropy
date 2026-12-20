"""Check values, visible data structures, selected state transitions and failures."""

from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import ICRS, Latitude, Longitude, SkyCoord, UnitSphericalRepresentation
from astropy.io import fits
from astropy.wcs import WCS

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development367.outcomes import inspect_fields
from docs.benchmarks.development367.study import truth as record_truth
from docs.benchmarks.development370.observations import state_digest, transition
from docs.benchmarks.development374.outcome import projection as pair
from docs.benchmarks.development374.study import truth as mapped_truth
from docs.benchmarks.development376.outcome import projection as unsigned
from docs.benchmarks.development376.study import truth as unsigned_truth
from docs.benchmarks.development377.oracle import truth as catalog_truth
from docs.benchmarks.development377.outcome import columns, hierarchy, messages, typename
from docs.benchmarks.development377.study import expected as catalog
from docs.benchmarks.development378.tasks import CASES, SAMPLE, STARS


def packed(value):
    return digest(canonical(value))


def array(a):
    if a is None:
        return None
    x = np.asarray(a)
    require(not x.dtype.hasobject, "plain data")
    return x.shape, x.strides, x.dtype.str, x.flags.num, digest(x.tobytes())


def frame(result, args):
    require(type(result) is SkyCoord and type(result.frame) is ICRS, "ICRS")
    d = result.data
    require(type(d) is UnitSphericalRepresentation and not d.differentials, "representation")
    require(d.shape == result.shape == (STARS,) and not result.isscalar, "coordinate shape")
    require(d.lon.wrap_angle == 360 * u.deg, "wrap")
    require(not np.shares_memory(d.lat, d.lon), "independent coordinates")
    out = []
    for value, src, cls in zip((d.lon, d.lat), args, (Longitude, Latitude), strict=True):
        require(type(value) is cls and value.unit is src.unit is u.deg, "angle")
        require(
            value.dtype == src.dtype and value.value.tobytes() == src.value.tobytes(), "all degrees"
        )
        require(all(not np.shares_memory(value, a) for a in args), "private coordinate")
        out.append((tuple(vars(value)), hierarchy(value)[0], array(value)))
    # Public attribute lookup, slice and scalar access prime representation caches.
    state = (tuple(vars(result)), tuple(vars(result.frame)), tuple(vars(d)))
    cut = result[::1000]
    points = [(result[i].ra.deg.hex(), result[i].dec.deg.hex()) for i in (0, STARS // 2, -1)]
    return state, out, points, array(cut.ra), array(cut.dec), array(result.ra), array(result.dec)


def quantity(tier, values, result):
    require(len(values) == SAMPLE and len(result) == SAMPLE, "size")
    if tier == "scalar":
        require(type(result) is list and len(set(map(id, result))) == SAMPLE, "scalar objects")
        require(all(type(v) is float for v in values), "float inputs")
        items = result
        numbers = np.asarray(values)
    else:
        require(tier == "collect" and type(result) is u.Quantity, "array quantity")
        require(all(type(x) is u.Quantity and x.unit is u.deg for x in values), "input units")
        numbers = np.asarray([x.value for x in values])
        items = [result]
    state = []
    owners = set()
    for q in items:
        require(type(q) is u.Quantity and q.unit is u.deg and q.dtype == np.float64, "quantity")
        require(q.shape == (() if tier == "scalar" else (SAMPLE,)), "shape")
        chain, owner = hierarchy(q)
        require(q.flags.writeable and id(owner) not in owners, "writable owner")
        owners.add(id(owner))
        state.append((chain, tuple(vars(q))))
    got = np.asarray([v.value for v in result]) if tier == "scalar" else result.value
    require(got.tobytes() == numbers.tobytes(), "all right ascensions")
    first = items[0]
    before = first.view(np.ndarray).flat[0]
    first.view(np.ndarray).flat[0] = -1
    original = values[0] if tier == "scalar" else values[0].value
    require(original == numbers[0] and first.view(np.ndarray).flat[0] == -1, "private edit")
    first.view(np.ndarray).flat[0] = before
    return array(got), packed(state)


def units(results):
    errors, records, identities = [], [], {}
    for i, x in enumerate(results):
        if type(x) is tuple:
            require(len(x) == 2 and x[0] == "ValueError" and type(x[1]) is str, "failure")
            errors.append(i)
            records.append(x)
            continue
        require(isinstance(x, u.UnitBase), "recognized unit")
        records.append(
            (
                typename(x),
                identities.setdefault(id(x), i),
                tuple(vars(x)),
                repr(x.scale),
                typename(x.scale),
                [(typename(b), b.name) for b in x.bases],
                [(typename(p), repr(p)) for p in x.powers],
                str(x),
                repr(x),
            )
        )
    require(
        errors == [26, 28, 30, 31, 32, 93, 94, 95, 96, 97, 98, 99, 100, 101], "failure positions"
    )
    return records


def wcs(obj):
    require(type(obj) is WCS and obj.sip is not None, "SIP")
    pixels = np.array(
        [
            [0.0, 0.0],
            [1.0, 1.0],
            0.5 * (np.array(obj.pixel_shape) - 1.0),
            np.array(obj.pixel_shape) - 1.0,
        ]
    )
    world = obj.all_pix2world(pixels, 0)
    inv = obj.all_world2pix(world, 0)
    require(np.isfinite(world).all() and np.allclose(inv, pixels, rtol=0, atol=1e-3), "invertible")
    state = dict(
        state=vars(obj),
        shape=obj.pixel_shape,
        header=digest(obj.to_header(relax=True).tostring().encode("ascii")),
        sip=[array(getattr(obj.sip, k, None)) for k in ("a", "b", "ap", "bp", "crpix")],
    )
    return state, [array(world), array(inv), array(obj.calc_footprint(center=False))]


def arguments(tier, args):
    if tier == "wcs":
        return packed([state_digest(h) for h in args[0]])
    if tier == "table":
        (rec,) = args
        require(type(rec) is fits.FITS_rec and not rec._converted, "fresh mapped records")
        return digest(rec.view(np.ndarray).view(np.uint8))
    if tier == "sky":
        return packed([array(x) for x in args])
    if tier == "collect":
        return packed([(x.value.hex(), str(x.unit)) for x in args[0]])
    if tier in ("unit", "scalar"):
        return packed(args)
    return packed([str(p) for p in args[0]] if tier != "read" else str(args[0]))


def outcome(tier, args, before, result, text, notes):
    expect = CASES[tier]
    require((tier == "info") == bool(text), "summary stdout")
    if tier not in ("table", "wcs"):
        require(before == arguments(tier, args), "changed input")
    if tier not in ("read", "table", "sky", "info", "collect"):
        require(type(result) is list, "list")
        if tier != "open":
            require(len(result) == expect.size, "count")
    target = Path("unexpected-output.fits")
    events = messages(notes)
    require(len(events) == {"read": 21, "wcs": 20}.get(tier, 0), "warning count")
    projection = None
    if tier == "open":
        state = pair("jwst_pair", result, target, False)
        require(
            packed(state) == packed(mapped_truth("jwst_pair")["answer"]), "mapped science/error"
        )
    elif tier == "getdata":
        state = unsigned("m13", result, target)
        require(packed(state) == packed(unsigned_truth("m13")["answer"]), "unsigned CCD pixels")
    elif tier == "read":
        state = columns(result, "medium", catalog_truth("medium"))
        require(packed(state) == catalog("medium")["state"], "DR12 read")
    elif tier == "table":
        ref = record_truth("medium")
        inspect_fields(result, ref, table=True)
        (rec,) = args
        require(before == digest(rec.view(np.ndarray).view(np.uint8)), "record content")
        require(list(rec._converted) == ["SDSS_NAME"], "text cache")
        names = rec._converted["SDSS_NAME"]
        require(not np.shares_memory(names, result["SDSS_NAME"]), "text copy")
        require(digest(names) == ref["columns"][0]["table"], "cached names")
        state = (packed(ref), typename(names), array(names))
    elif tier == "header":
        require(len(set(map(id, result))) == len(result), "distinct headers")
        state = [state_digest(h) for h in result]
        # The edit, round trip and independent copy run after timing.
        first = transition(result[0])
        require(state[1:] == [state_digest(h) for h in result[1:]], "unrelated headers")
        state = (
            state,
            first[0],
            first[2],
            digest(first[3]),
            first[4],
            digest(first[5]),
            *first[6:],
        )
    elif tier == "sky":
        state = frame(result, args)
    elif tier == "getval":
        require(all(type(v) is str and v == "NRS2" for v in result), "detectors")
        state = result
    elif tier == "wcs":
        require(len(set(map(id, result))) == len(result), "distinct WCS objects")
        metadata, coordinates = zip(*(wcs(x) for x in result), strict=True)
        state = metadata, arguments(tier, args)
        # Preserve every transformed byte for exact within-machine comparisons.
        projection = packed(coordinates)
    elif tier == "info":
        require(result is None and all(str(p) in text for p in args[0]), "printed file names")
        state = len(text)
    elif tier in ("collect", "scalar"):
        state = quantity(tier, args[0], result)
    else:
        require(tier == "unit", "task")
        state = units(result)
    require(events == messages(notes), "unexpected warning during validation")
    return dict(
        before=before,
        state=packed(state),
        derived=projection,
        warnings=len(events),
        messages=packed(events),
        stdout=digest(text.encode("utf-8")),
        chars=len(text),
    )
