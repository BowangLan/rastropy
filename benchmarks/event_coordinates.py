"""Vectorized coordinate construction from FITS-like event columns and SDSS."""

import hashlib
from contextlib import nullcontext

CASES = {
    "sky_batch_fits_columns": "Construct ICRS from contiguous big-endian float32 Columns",
    "sky_batch_fits_records": "Construct ICRS from interleaved big-endian float64 Columns",
    "sky_batch_fits_cone": "Resolve event columns by name and apply an angular cut",
    "sky_batch_sdss_columns": "Read SDSS and select quasars directly from table columns",
}

ROUTE = ("coordinates.SkyCoord.table", "rust", "degree columns")


def fixture(tier, seed, case):
    import numpy as np
    from astropy import units as u
    from astropy.table import Table

    from .sky_batch import simulated

    x, y, edges = simulated(tier, seed)
    if case == "sky_batch_fits_columns":
        a, b = x.astype(">f4"), y.astype(">f4")
    else:
        # One row has an event identifier, timestamp, direction and energy.
        dtype = ">f8" if case == "sky_batch_fits_records" else ">f4"
        rows = np.zeros(
            len(x),
            dtype=[
                ("id", ">i8"),
                ("time", ">f8"),
                ("ra", dtype),
                ("dec", dtype),
                ("energy", ">f8" if dtype == ">f8" else ">f4"),
            ],
        )
        a, b = rows["ra"], rows["dec"]
        a[:], b[:] = x, y
    a[a == 360] = 0
    tab = Table([a, b], names=("ra", "dec"), units=[u.deg, u.deg], copy=False)
    assert np.shares_memory(a, tab["ra"]) and np.shares_memory(b, tab["dec"])
    return tab, edges


def make(case, tier, seed, path):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import ICRS, SkyCoord, UnitSphericalRepresentation
    from astropy.table import Table

    from rastropy import accelerate_coordinates
    from rastropy.table import Table as FastTable

    from .fixed_width import sdss_options
    from .sky_batch import SHAPES, read_sdss
    from .workloads import Workload

    survey = case == "sky_batch_sdss_columns"
    cone = survey or case == "sky_batch_fits_cone"
    if survey:
        if tier != "medium" or path is None:
            raise ValueError("supply the complete SDSS DR7 table at medium tier")
        options = sdss_options(path)
        x, y, edges = read_sdss(path)
    else:
        if tier not in SHAPES or path is not None:
            raise ValueError("FITS simulations require a fixed tier and no SDSS input")
        catalog, edges = fixture(tier, seed, case)
        x, y = np.asarray(catalog["ra"]), np.asarray(catalog["dec"])
    n = len(x)
    center = SkyCoord(ra=180 * u.deg, dec=30 * u.deg)

    def measure(role):
        with accelerate_coordinates() if role == "rust" else nullcontext():
            if survey:
                if role == "columns":
                    raw = np.ascontiguousarray(
                        np.loadtxt(path, skiprows=80, usecols=(1, 2, 3), unpack=True)
                    )
                    table = Table(list(raw), names=["ra", "dec", "z"], copy=False)
                else:
                    reader = FastTable if role == "rust" else Table
                    table = reader.read(path, **options)
                sky = SkyCoord(table["ra"], table["dec"], unit="deg")
            elif role == "columns":
                sky = SkyCoord(ICRS(catalog["ra"], catalog["dec"], copy=False))
            elif cone:
                sky = SkyCoord.guess_from_table(catalog)
            else:
                sky = SkyCoord(catalog["ra"], catalog["dec"], unit="deg", frame="icrs")
            if (
                type(sky) is not SkyCoord
                or type(sky.frame) is not ICRS
                or type(sky.data) is not UnitSphericalRepresentation
            ):
                raise AssertionError("coordinate classes changed")
            out = {}
            for name, angle in (("ra", sky.data.lon), ("dec", sky.data.lat)):
                if (
                    angle.shape != (n,)
                    or angle.dtype != x.dtype
                    or angle.unit is not u.deg
                    or not angle.flags.owndata
                    or "info" not in vars(angle)
                    or angle.info.name != name
                    or angle.info.meta
                ):
                    raise AssertionError("direction layout or metadata changed")
                out[name] = angle.value
            if cone:
                out["in_field"] = sky.separation(center) < 10 * u.deg
            if survey:
                out["redshift"] = np.asarray(table["z"])
                out["high_z"] = out["in_field"] & (out["redshift"] > 2.0)
            return out

    return Workload(
        case,
        lambda: measure("reference"),
        lambda: measure("rust"),
        n,
        rtol=0,
        atol=0,
        category="coordinates",
        description=CASES[case],
        controls={"columns": lambda: measure("columns")},
        fixture_metadata=dict(
            rows=n,
            blocks=len(edges) + 1,
            shape=[n],
            ra_sha256=hashlib.sha256(x.tobytes()).hexdigest(),
            dec_sha256=hashlib.sha256(y.tobytes()).hexdigest(),
            cuts_sha256=hashlib.sha256(edges).hexdigest(),
            observations=survey,
            gzip_in_clock=survey,
            project_votes=0,
            construction_in_clock=True,
            table_input=True,
            direct_columns=True,
            dtype=x.dtype.str,
            stride=x.strides[0],
            angular_cut=cone,
        ),
    )
