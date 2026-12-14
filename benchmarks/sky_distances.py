"""Angular distances, with complete numerical outputs and a direct NumPy control."""

import hashlib
from contextlib import nullcontext

CASES = {
    "sky_distance_events": "Event directions from big-endian float32 to one ICRS field center",
    "sky_distance_neighbors": "Great-circle steps along individual float64 survey tracks",
    "sky_distance_fields": "Per-field offset from the initial direction in separate pointings",
}
ROUTE = ("coordinates.SkyCoord.separation", "rust", "degree Vincenty")


def numpy_degrees(first, second):
    import numpy as np

    # Use the same angular formula with plain arrays, outside the Quantity API.
    scale = np.pi / 180
    a, b, c, d = (np.asarray(v) for s in (first, second) for v in (s.data.lon, s.data.lat))
    delta = (c - a) * scale
    s1, c1 = np.sin(b * scale), np.cos(b * scale)
    s2, c2 = np.sin(d * scale), np.cos(d * scale)
    cos_delta = np.cos(delta)
    x = c2 * np.sin(delta)
    y = c1 * s2 - s1 * c2 * cos_delta
    z = s1 * s2 + c1 * c2 * cos_delta
    return np.arctan2(np.hypot(x, y), z) * (180 / np.pi)


def build(case, tier, seed, path):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import Angle, SkyCoord

    from rastropy import accelerate_coordinates

    from .sky_batch import SHAPES, simulated
    from .workloads import Workload

    if path is not None or tier not in SHAPES:
        raise ValueError("separation fixtures use generated directions at a fixed size")
    blocks, width = SHAPES[tier]
    x, y, cuts = simulated(tier, seed)
    fields = case == "sky_distance_fields"
    if case == "sky_distance_events":
        x, y = x.astype(">f4"), y.astype(">f4")
        x[x == 360] = 0
    obj = SkyCoord(x, y, unit="deg")
    if fields:
        targets = [(obj[i : i + width], obj[i]) for i in range(0, len(x), width)]
    elif case == "sky_distance_neighbors":
        # The last row compares to the start of the same track.
        previous = SkyCoord(
            *(np.roll(a.reshape(blocks, width), 1, axis=1).ravel() for a in (x, y)), unit="deg"
        )
        targets = [(obj, previous)]
    else:
        targets = [(obj, SkyCoord(180.0, 30.0, unit="deg"))]
    radius = 10.0 if case == "sky_distance_events" else 0.1

    def run(role):
        with accelerate_coordinates() if role == "rust" else nullcontext():
            distances = []
            for source, center in targets:
                if role == "numpy":
                    values = numpy_degrees(source, center)
                else:
                    angle = source.separation(center)
                    if type(angle) is not Angle or angle.unit is not u.deg:
                        raise AssertionError("angle type or unit changed")
                    values = angle.value
                if values.dtype.str != "<f8" or values.shape != source.shape:
                    raise AssertionError("unexpected distance layout")
                distances.append(values)
            values = np.concatenate(distances) if fields else distances[0].view()
            return dict(degrees=values, within=values < radius)

    return Workload(
        case,
        lambda: run("astropy"),
        lambda: run("rust"),
        len(x),
        category="coordinates",
        description=CASES[case],
        rtol=0,
        atol=0,
        controls={"columns": lambda: run("numpy")},
        fixture_metadata=dict(
            rows=len(x),
            blocks=blocks,
            width=width,
            calls=len(targets),
            dtype=x.dtype.str,
            radius=radius,
            ra_sha256=hashlib.sha256(x).hexdigest(),
            dec_sha256=hashlib.sha256(y).hexdigest(),
            cuts_sha256=hashlib.sha256(cuts).hexdigest(),
            construction_in_clock=False,
            project_votes=0,
        ),
    )
