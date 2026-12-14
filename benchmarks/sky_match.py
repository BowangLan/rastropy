"""Nearest detections in streaming batches, with a one-call Astropy control."""

import hashlib
from pathlib import Path

from .sky_search import SDSS_ROWS, SDSS_SHA

MATCH_CASES = {
    "match_sdss": "SDSS DR7 identifier positions against a prepared immutable quasar catalog",
    "match_sdss_stream": "Read SDSS DR7 and match identifier positions in successive batches",
    "match_mutable": "Batches of follow-up positions against a prepared mutable sky catalog",
    "match_immutable": "Batches of follow-up positions against a prepared immutable sky catalog",
    "match_stream": "Build immutable catalog and tree, then match successive follow-up batches",
}
SIZES = dict(smoke=4096, medium=131072, large=1048576, super=2097152)
BATCH_SIZE = 64
BATCHES = 4
KEY = "_kdtree_sky"


def estimate(case, tier):
    if case.startswith("match_sdss"):
        return 700, False
    if tier not in SIZES:
        return float(1 << 31), True
    return 400 + 420 * SIZES[tier] / 2**20, tier in ("large", "super")


def observed(path, seed):
    import numpy as np

    from .coordinate_text import fixed_digits

    names, ra, dec = np.loadtxt(
        path, skiprows=80, usecols=(0, 1, 2), dtype="S18,f8,f8", unpack=True
    )
    if len(ra) != SDSS_ROWS:
        raise ValueError("incomplete SDSS catalog")
    idx = np.random.default_rng(seed).choice(len(names), BATCHES * BATCH_SIZE, replace=False)
    hours, lat = fixed_digits(np.char.add(b"J", names[idx]))
    return ra.copy(), dec.copy(), hours * 15, lat


def generated(tier, seed):
    import numpy as np

    rng = np.random.default_rng(seed)
    m = SIZES[tier]
    n = BATCH_SIZE * BATCHES
    ra = rng.uniform(0, 360, m)
    dec = np.rad2deg(np.arcsin(rng.uniform(-0.99, 0.99, m)))
    x = rng.uniform(0, 360, n)
    y = np.rad2deg(np.arcsin(rng.uniform(-0.99, 0.99, n)))
    k = 3 * n // 4
    i = rng.choice(m, k, replace=False)
    x[:k] = ra[i] + rng.normal(0, 0.15 / 3600, k)
    y[:k] = dec[i] + rng.normal(0, 0.15 / 3600, k)
    return ra, dec, x, y


def directions(cls, ra, dec, immutable):
    """Construct the same catalog for both packages from standard Astropy inputs."""
    import numpy as np
    from astropy.coordinates import ICRS, Latitude, Longitude

    if not immutable:
        return cls(ra, dec, unit="deg")
    lon = Longitude(np.frombuffer(ra.tobytes(), dtype=float), unit="deg", copy=False)
    lat = Latitude(np.frombuffer(dec.tobytes(), dtype=float), unit="deg", copy=False)
    return cls(ICRS(lon, lat, copy=False), copy=False)


def build_match(case, tier, seed, path=None):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    from rastropy.coordinates import SkyCoord as Candidate

    from .workloads import Workload

    survey = case in ("match_sdss", "match_sdss_stream")
    fresh = case in ("match_stream", "match_sdss_stream")
    immutable = case != "match_mutable"
    if survey:
        if (
            path is None
            or tier != "medium"
            or not Path(path).is_file()
            or not 0 < Path(path).stat().st_size <= 16 * 2**20
            or hashlib.sha256(Path(path).read_bytes()).hexdigest() != SDSS_SHA
        ):
            raise ValueError("use --tier medium and the complete pinned --sdss-dr7 file")
        m = SDSS_ROWS
        fixture = None if fresh else observed(path, seed)
    else:
        if path is not None or tier not in SIZES or case not in MATCH_CASES:
            raise ValueError("generated matches use smoke through super without a file")
        fixture = generated(tier, seed)
        m = SIZES[tier]

    if not fresh:
        ra, dec, x, y = fixture
        shared = directions(SkyCoord, ra, dec, immutable)
        SkyCoord(x[:1], y[:1], unit="deg").match_to_catalog_sky(shared)
        tree = shared.cache[KEY]

    def evaluate(cls, vectorized=False):
        ra, dec, x, y = observed(path, seed) if fixture is None else fixture
        cat = directions(cls, ra, dec, immutable) if fresh else shared
        query = cls(x, y, unit="deg")
        width = len(x) if vectorized else BATCH_SIZE
        chunks = [query[i : i + width].match_to_catalog_sky(cat) for i in range(0, len(x), width)]
        if KEY not in cat.cache or (not fresh and cat.cache[KEY] is not tree):
            raise AssertionError("unexpected tree state")
        index, angle, distance = [np.concatenate(part) for part in zip(*chunks, strict=True)]
        return dict(
            index=index, separation=angle, distance=distance, within_one=angle < 1 * u.arcsec
        )

    return Workload(
        case,
        lambda: evaluate(SkyCoord),
        lambda: evaluate(Candidate),
        BATCH_SIZE * BATCHES,
        atol=0,
        rtol=0,
        category="coordinates",
        description=MATCH_CASES[case],
        controls={"vectorized": lambda: evaluate(SkyCoord, True)},
        fixture_metadata=dict(
            catalog=m,
            queries=BATCH_SIZE * BATCHES,
            batches=BATCHES,
            immutable=immutable,
            tree_in_clock=fresh,
            gzip_in_clock=survey and fresh,
            observations=survey,
            input_sha256=SDSS_SHA if survey else None,
            project_votes=0,
        ),
    )
