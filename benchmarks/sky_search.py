"""Sparse survey searches with genuine cached and uncached catalogue calls."""

import hashlib
from pathlib import Path

OBSERVED = {
    "sky_sdss": "SDSS DR7 quasar pairs, per-source 1 Mpc aperture, prepared tree",
    "sky_sdss_cold": "SDSS DR7 quasar pairs including fresh catalogue KDTree construction",
    "sky_sdss_pipeline": "Read SDSS DR7, calculate proper apertures and select background pairs",
}
SCALED = {
    "sky_variable": "Survey cross-match, individual angular uncertainty radii",
    "sky_fixed": "Survey cross-match, shared angular radius",
    "space_variable": "Survey cross-match, individual 3D uncertainty radii",
}
SEARCH_CASES = OBSERVED | SCALED
# Number of query positions and catalogue rows. Selected independently of
# observed timing, with larger catalogues than query lists like survey follow-up.
SIZES = dict(
    smoke=(256, 2000), medium=(10000, 100000), large=(100000, 1000000), super=(250000, 5000000)
)
SDSS_SHA = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
SDSS_ROWS = 105783


def estimate(case, tier):
    if case in OBSERVED:
        return 640, False
    if tier not in SIZES:
        return float(1 << 31), True
    n, m = SIZES[tier]
    return 300 + (n * 1600 + m * 640) / 2**20, tier in ("large", "super")


def read_observed(path):
    import numpy as np
    from astropy import units as u
    from astropy.cosmology import Planck18

    ra, dec, z = np.loadtxt(path, skiprows=80, usecols=(1, 2, 3), unpack=True)
    if len(z) != SDSS_ROWS or not np.all(z > 0):
        raise ValueError("invalid SDSS quasar catalogue")
    radius = (1 * u.Mpc * Planck18.arcsec_per_kpc_proper(z)).to(u.arcsec)
    return ra, dec, z, radius


def generated(tier, seed, space, fixed):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    n, m = SIZES[tier]
    rng = np.random.default_rng(seed)
    ra = rng.uniform(0, 360, m)
    dec = np.rad2deg(np.arcsin(rng.uniform(-0.75, 0.75, m)))
    qra = rng.uniform(0, 360, n)
    qdec = np.rad2deg(np.arcsin(rng.uniform(-0.75, 0.75, n)))
    # Half of the observations were generated near actual catalogue rows.
    count = n // 2
    qra[:count] = ra[:count] + rng.normal(0, 0.4 / 3600, count)
    qdec[:count] = dec[:count] + rng.normal(0, 0.4 / 3600, count)
    # Intentional independent rows at identical positions test multi-matches.
    ra[-count::32] = ra[:count:32]
    dec[-count::32] = dec[:count:32]
    qopts, copts = {}, {}
    if space:
        distance = rng.uniform(0.5, 3.5, m)
        qdist = rng.uniform(0.5, 3.5, n)
        qdist[:count] = distance[:count] + rng.normal(0, 0.0001, count)
        distance[-count::32] = distance[:count:32]
        qopts["distance"] = qdist * u.kpc
        copts["distance"] = distance * u.kpc
        radius = rng.uniform(0.1, 1.0, n) * u.pc
    else:
        radius = 2.0 * u.arcsec if fixed else rng.uniform(0.5, 3.0, n) * u.arcsec
    return (
        SkyCoord(qra * u.deg, qdec * u.deg, **qopts),
        SkyCoord(ra * u.deg, dec * u.deg, **copts),
        radius,
    )


def pack(result):
    i, j, angle, distance = result
    return dict(first=i, second=j, angle=angle, physical=distance)


def build_search(case, tier, seed, path):
    from astropy import coordinates as original

    from rastropy import coordinates as candidate

    from .workloads import Workload

    observed = case in OBSERVED
    space = case == "space_variable"
    pipeline = case == "sky_sdss_pipeline"
    cached = case not in ("sky_sdss_cold", "sky_sdss_pipeline")
    key = "kdtree_3d" if space else "kdtree_sky"
    method = "search_around_3d" if space else "search_around_sky"
    if observed:
        if path is None or tier != "medium":
            raise ValueError("SDSS searches use --sdss-dr7 and --tier medium for the entire file")
        path = Path(path)
        if (
            not path.is_file()
            or not 0 < path.stat().st_size <= 16 * 2**20
            or hashlib.sha256(path.read_bytes()).hexdigest() != SDSS_SHA
        ):
            raise ValueError("requires the pinned SDSS DR7 quasar catalogue")
        n = m = SDSS_ROWS
        if not pipeline:
            ra, dec, _, limit = read_observed(path)
            x = y = original.SkyCoord(ra, dec, unit="deg")
    else:
        if path is not None or tier not in SIZES:
            raise ValueError(
                "generated sky search requires smoke, medium, large or super and no input file"
            )
        n, m = SIZES[tier]
        x, y, limit = generated(tier, seed, space, case == "sky_fixed")

    if cached:
        # Both roles use the same genuinely constructed read-only-in-this-test
        # reference cache. The Rust grid is rebuilt inside each timed search.
        one = limit if limit.isscalar else limit[:1]
        getattr(original, method)(x[:1], y, one)
        tree = y.cache[key]

    def evaluate(package):
        if pipeline:
            ra, dec, z, radius = read_observed(path)
            catalog = package.SkyCoord(ra, dec, unit="deg")
            result = package.search_around_sky(catalog, catalog, radius)
            i, j = result[:2]
            keep = z[j] > z[i] + 0.2
            return dict(**pack(result), foreground=i[keep], background=j[keep])
        if not cached:
            y.cache.pop(key, None)
        out = getattr(package, method)(x, y, limit)
        if key not in y.cache or (cached and y.cache[key] is not tree):
            raise AssertionError("catalogue KDTree state changed")
        return pack(out)

    return Workload(
        case,
        lambda: evaluate(original),
        lambda: evaluate(candidate),
        n,
        rtol=0,
        atol=0,
        category="coordinates",
        description=SEARCH_CASES[case],
        fixture_metadata=dict(
            rows=n,
            catalog_rows=m,
            observations=observed,
            original_cached_tree=cached,
            scalar_radius=case == "sky_fixed",
            file_and_cosmology_in_clock=pipeline,
            project_votes=0,
            sdss_sha256=SDSS_SHA if observed else None,
        ),
    )
