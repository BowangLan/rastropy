"""Assemble incoming coordinate blocks or select a field in the DR7 quasar catalog."""

import hashlib
from contextlib import nullcontext
from pathlib import Path

from . import event_coordinates, sky_distances
from .sky_search import SDSS_ROWS, SDSS_SHA

DIRECT = {"sky_batch_columns": "f8", "sky_batch_columns_f32": "f4"}
BATCH_CASES = {
    **event_coordinates.CASES,
    **sky_distances.CASES,
    "sky_batch_columns": "Construct directions from two float64 degree arrays",
    "sky_batch_columns_f32": "Construct directions from two float32 degree arrays",
    "sky_batch_build": "Create field coordinates from columns and assemble their SkyCoord list",
    "sky_batch_sdss_table": "Read DR7 with Table.read and select high-redshift targets in a field",
    "sky_batch": "Assemble coordinate blocks using SkyCoord(list)",
    "sky_batch_stack": "Stack uniform exposure catalogs using np.stack",
    "sky_batch_join": "Join successive detections with np.concatenate",
    "sky_batch_sdss": "Collect DR7 coordinate groups and select a ten-degree field",
    "sky_batch_sdss_file": "Read DR7, create coordinate groups and select a ten-degree field",
}
SHAPES = {
    "smoke": (32, 8),
    "medium": (400, 250),
    "large": (500, 2000),
    "super": (512, 8192),
    "huge": (1000, 10000),
}
ROUTES = {"sky_batch_stack": "stack", "sky_batch_join": "concatenate"}


SEPARATION = sky_distances.ROUTE


def expected_routes(case, fixture):
    if case in sky_distances.CASES:
        return {SEPARATION: fixture["calls"]}
    if case in event_coordinates.CASES:
        routes = {event_coordinates.ROUTE: 1}
        if fixture["angular_cut"]:
            routes[SEPARATION] = 1
        return routes
    operations = {}
    if case not in DIRECT:
        operations[
            (
                "coordinates.SkyCoord." + ROUTES.get(case, "sequence"),
                "rust",
                "homogeneous directions",
            )
        ] = 1
    if case in DIRECT or case in {"sky_batch_build", "sky_batch_sdss_file", "sky_batch_sdss_table"}:
        operations[("coordinates.SkyCoord.columns", "rust", "canonical degrees")] = (
            1 if case in DIRECT else fixture["blocks"]
        )
    if case.startswith("sky_batch_sdss"):
        operations[SEPARATION] = 1
    return operations


def estimate(case, tier):
    if case in ("sky_batch_sdss_table", "sky_batch_sdss_columns"):
        return 1600, False
    if case.startswith("sky_batch_sdss"):
        return 700, False
    if tier not in SHAPES:
        return float(1 << 31), True
    blocks, width = SHAPES[tier]
    if case in event_coordinates.CASES or case in sky_distances.CASES:
        return 520 + blocks * width * 300 / 2**20, tier in ("large", "super", "huge")
    return 480 + blocks * width * 180 / 2**20, tier in ("large", "super", "huge")


def read_sdss(path):
    import numpy as np

    x, y = np.loadtxt(path, skiprows=80, usecols=(1, 2), unpack=True)
    if len(x) != SDSS_ROWS:
        raise ValueError("incomplete SDSS DR7 input")
    # One minute of right ascension per segment, retaining the published order.
    segment = np.floor(x * 4)
    return x.copy(), y.copy(), np.flatnonzero(np.diff(segment)) + 1


def simulated(tier, seed):
    import numpy as np

    blocks, width = SHAPES[tier]
    rng = np.random.default_rng(seed)
    # Detections from successive fields with unequal declinations.
    ra = np.remainder(rng.uniform(0, 360, (blocks, 1)) + rng.normal(0, 0.08, (blocks, width)), 360)
    dec = rng.uniform(-80, 80, (blocks, 1)) + rng.normal(0, 0.08, (blocks, width))
    return ra.ravel(), dec.ravel(), np.arange(width, width * blocks, width)


def build_batch(case, tier, seed, path=None):
    if case in sky_distances.CASES:
        return sky_distances.build(case, tier, seed, path)
    if case in event_coordinates.CASES:
        return event_coordinates.make(case, tier, seed, path)

    import numpy as np
    from astropy import units as u
    from astropy.coordinates import ICRS, SkyCoord, UnitSphericalRepresentation

    from rastropy import accelerate_coordinates

    from .workloads import Workload

    survey = case.startswith("sky_batch_sdss")
    table_input = case == "sky_batch_sdss_table"
    file_input = case == "sky_batch_sdss_file" or table_input
    build_in_clock = file_input or case == "sky_batch_build"
    direct = case in DIRECT
    if case not in BATCH_CASES:
        raise ValueError("unknown batch benchmark")
    if survey:
        if (
            path is None
            or tier != "medium"
            or not Path(path).is_file()
            or Path(path).stat().st_size > 16 * 2**20
            or hashlib.sha256(Path(path).read_bytes()).hexdigest() != SDSS_SHA
        ):
            raise ValueError("supply the original SDSS DR7 quasar file at medium tier")
        x, y, cuts = read_sdss(path)
        if table_input:
            from astropy.table import Table

            from rastropy.table import Table as FastTable

            from .fixed_width import sdss_options

            options = sdss_options(Path(path))
    else:
        if case not in BATCH_CASES or tier not in SHAPES or path is not None:
            raise ValueError("coordinate batches use fixed simulation sizes")
        x, y, cuts = simulated(tier, seed)
        if case == "sky_batch_columns_f32":
            x, y = x.astype("f4"), y.astype("f4")
            # Rounding can reach 360, so canonicalize the generated values
            # before all four roles see the numeric catalog.
            x %= np.float32(360.0)
    n = len(x)
    blocks = len(cuts) + 1
    stack = case == "sky_batch_stack"
    shape = SHAPES[tier] if stack else (n,)
    center = SkyCoord(ra=180 * u.deg, dec=30 * u.deg) if survey else None

    def objects(a, b, edges):
        return [
            SkyCoord(lon, lat, unit="deg")
            for lon, lat in zip(np.split(a, edges), np.split(b, edges), strict=True)
        ]

    prepared = None if build_in_clock or direct else objects(x, y, cuts)

    def evaluate(role):
        with accelerate_coordinates() if role == "rust" else nullcontext():
            parts = prepared
            if table_input:
                if role == "columns":
                    # All three outputs are contiguous column views, just as
                    # np.asarray(table[name]) is a view of the input Column.
                    a, b, z = np.ascontiguousarray(
                        np.loadtxt(path, skiprows=80, usecols=(1, 2, 3), unpack=True)
                    )
                else:
                    cls = FastTable if role == "rust" else Table
                    cat = cls.read(path, **options)
                    a, b, z = (np.asarray(cat[k]) for k in ("ra", "dec", "z"))
                edges = np.flatnonzero(np.diff(np.floor(a * 4))) + 1
                if len(edges) + 1 != blocks:
                    raise AssertionError("group boundaries changed")
            elif file_input:
                a, b, edges = read_sdss(path)
            elif build_in_clock or direct:
                a, b, edges = x, y, cuts
            if build_in_clock and role != "columns":
                parts = objects(a, b, edges)
            if direct:
                if role == "columns":
                    sky = SkyCoord(ICRS(a << u.deg, b << u.deg), copy=False)
                else:
                    sky = SkyCoord(ra=a, dec=b, unit="deg")
            elif role == "columns":
                if not build_in_clock:
                    op = np.stack if stack else np.concatenate
                    a = op([v.frame.data.lon.value for v in parts])
                    b = op([v.frame.data.lat.value for v in parts])
                sky = SkyCoord(a, b, unit="deg")
            elif stack:
                sky = np.stack(parts)
            elif case == "sky_batch_join":
                sky = np.concatenate(parts)
            else:
                sky = SkyCoord(parts)
            if (
                type(sky) is not SkyCoord
                or type(sky.frame) is not ICRS
                or sky.shape != shape
                or type(sky.frame.data) is not UnitSphericalRepresentation
                or sky.frame.data.lon.unit is not u.deg
                or sky.frame.data.lat.unit is not u.deg
            ):
                raise AssertionError("coordinate metadata changed")
            result = dict(
                ra=sky.frame.data.lon.value.reshape(-1), dec=sky.frame.data.lat.value.reshape(-1)
            )
            if survey:
                result["in_field"] = sky.separation(center) < 10 * u.deg
                if table_input:
                    result["redshift"] = z
                    result["high_z"] = result["in_field"] & (z > 2.0)
            return result

    return Workload(
        case,
        lambda: evaluate("reference"),
        lambda: evaluate("rust"),
        n,
        rtol=0,
        atol=0,
        category="coordinates",
        description=BATCH_CASES[case],
        controls={"columns": lambda: evaluate("columns")},
        fixture_metadata=dict(
            rows=n,
            blocks=blocks,
            shape=list(shape),
            ra_sha256=hashlib.sha256(x).hexdigest(),
            dec_sha256=hashlib.sha256(y).hexdigest(),
            cuts_sha256=hashlib.sha256(cuts).hexdigest(),
            observations=survey,
            gzip_in_clock=file_input,
            project_votes=0,
            construction_in_clock=build_in_clock or direct,
            direct_columns=direct,
            table_input=table_input,
        ),
    )
