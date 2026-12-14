"""Validate compact catalog designations by matching them to sky positions."""

import hashlib
from pathlib import Path

from .fixed_width import sdss_options
from .sky_search import SDSS_ROWS, SDSS_SHA

TEXT_CASES = {
    "sky_names_galactic": "Resolve SDSS designations and select Galactic latitude bands",
    "sky_names_sdss": "Read SDSS DR7, decode compact source names and match to published positions",
    "sky_names_match": "Resolve compact designations against a larger astrometric catalog",
}
SIZES = dict(smoke=(256, 1024), medium=(8192, 32768), large=(32768, 262144), super=(65536, 2097152))


def estimate(case, tier):
    if case in ("sky_names_sdss", "sky_names_galactic"):
        return 1850, True
    if tier not in SIZES:
        return float(1 << 31), True
    n, m = SIZES[tier]
    return 430 + (n * 3600 + m * 600) / 2**20, tier in ("large", "super")


def fixed_digits(names):
    """A narrower vectorized control for this exact 19-byte ASCII layout only."""
    import numpy as np

    data = np.asarray(names, dtype="S19").view(np.uint8).reshape(-1, 19)
    numbers = data.astype(np.float64) - 48

    def pair(i):
        return 10 * numbers[:, i] + numbers[:, i + 1]

    ra = pair(1) + pair(3) / 60
    ra += (pair(5) * 100 + pair(8)) / 100 / 3600
    dec = pair(11) + pair(13) / 60
    dec += (pair(15) * 10 + numbers[:, 18]) / 10 / 3600
    return ra, np.copysign(dec, np.where(data[:, 10] == 45, -1.0, 1.0))


def generated(n, m, seed):
    import numpy as np

    rng = np.random.default_rng(seed)
    # Quantize the text at 0.01 seconds of time and 0.1 arcsec of latitude.
    row_ra = rng.integers(0, 24 * 360000, n)
    row_dec = rng.integers(-85 * 36000, 85 * 36000, n)

    def label(x, y):
        a, b = int(x), abs(int(y))
        suffix = "-" if y < 0 else "+"
        return (
            f"J{a // 360000:02}{a // 6000 % 60:02}{a // 100 % 60:02}.{a % 100:02}"
            f"{suffix}{b // 36000:02}{b // 600 % 60:02}{b // 10 % 60:02}.{b % 10}"
        )

    names = np.array([label(x, y) for x, y in zip(row_ra, row_dec, strict=True)], dtype="U19")
    ra = rng.uniform(0.0, 360.0, m)
    dec = np.rad2deg(np.arcsin(rng.uniform(-1.0, 1.0, m)))
    # The query list is incomplete. A quarter have no injected counterpart.
    k = n * 3 // 4
    ra[:k] = row_ra[:k] / 24000.0 + rng.normal(0, 0.15 / 3600, k)
    dec[:k] = row_dec[:k] / 36000.0 + rng.normal(0, 0.15 / 3600, k)
    return names, ra, dec


def build_text(case, tier, seed, path=None):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.table import Table

    from rastropy.coordinates import SkyCoord as Candidate
    from rastropy.table import Table as FastTable

    from .workloads import Workload

    observed = case in ("sky_names_sdss", "sky_names_galactic")
    if observed:
        if tier != "medium" or path is None:
            raise ValueError("complete sky designations require --tier medium and --sdss-dr7")
        source = Path(path)
        opts = sdss_options(source)
        opts["include_names"] = ["sdss_id", "ra", "dec"]
        n = m = SDSS_ROWS
        sha = SDSS_SHA
        if case == "sky_names_galactic":
            return galactic(source)
    else:
        if path is not None or tier not in SIZES or case != "sky_names_match":
            raise ValueError("generated sky names require smoke through super without a file")
        n, m = SIZES[tier]
        fixture = generated(n, m, seed)
        digest = hashlib.sha256()
        for x in fixture:
            digest.update(x)
        sha = digest.hexdigest()

    def evaluate(cls, table_cls, control=False):
        if observed:
            rows = table_cls.read(source, **opts)
            names = np.char.add("J", np.asarray(rows["sdss_id"]))
            ra, dec = np.asarray(rows["ra"]), np.asarray(rows["dec"])
            if names.shape != (n,) or names.dtype.str != "<U19":
                raise ValueError("unexpected survey designation column")
        else:
            names, ra, dec = fixture
        values = fixed_digits(names) if control else (names,)
        query = cls(*values, unit=(u.hourangle, u.deg))
        catalog = cls(ra, dec, unit=u.deg)
        index, separation, distance = query.match_to_catalog_sky(catalog)
        return dict(
            ra_deg=query.ra.value,
            dec_deg=query.dec.value,
            index=index,
            separation=separation,
            distance=distance,
            within_one=separation < 1 * u.arcsec,
        )

    return Workload(
        case,
        lambda: evaluate(SkyCoord, Table),
        lambda: evaluate(Candidate, FastTable),
        n,
        rtol=0,
        atol=0,
        category="coordinates",
        description=TEXT_CASES[case],
        controls={"fixed_digits": lambda: evaluate(SkyCoord, Table, True)},
        fixture_metadata=dict(
            observations=observed,
            queries=n,
            catalog=m,
            input_sha256=sha,
            gzip_in_clock=observed,
            tree_in_clock=True,
            project_votes=0,
        ),
    )


def galactic(source):
    """A downstream coordinate selection starting from the published names."""
    import gzip
    from itertools import islice

    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    from rastropy import accelerate_angle_parsing

    from .workloads import Workload

    with gzip.open(source, "rt", encoding="ascii") as stream:
        names = np.array(["J" + line[:18] for line in islice(stream, 80, None)])
    if names.shape != (SDSS_ROWS,) or names.dtype.str != "<U19":
        raise ValueError("unexpected SDSS designations")

    def evaluate(control=False):
        values = fixed_digits(names) if control else (names,)
        positions = SkyCoord(*values, unit=(u.hourangle, u.deg))
        gal = positions.galactic
        high = np.abs(gal.b) >= 45 * u.deg
        return dict(
            ra_deg=positions.ra.value,
            dec_deg=positions.dec.value,
            longitude_deg=gal.l.deg,
            latitude_deg=gal.b.deg,
            high_latitude=high,
        )

    def scoped():
        with accelerate_angle_parsing() as owner:
            result = evaluate()
        if not owner.restored or owner.counts["coordinate_batches"] != 1:
            raise RuntimeError("original SkyCoord did not complete a single native batch")
        return result

    name = "sky_names_galactic"
    return Workload(
        name,
        evaluate,
        scoped,
        len(names),
        rtol=0,
        atol=0,
        category="coordinates",
        description=TEXT_CASES[name],
        controls={"fixed_digits": lambda: evaluate(True)},
        fixture_metadata=dict(
            observations=True,
            queries=len(names),
            input_sha256=hashlib.sha256(names).hexdigest(),
            archive_sha256=SDSS_SHA,
            gzip_in_clock=False,
            scope_in_clock=True,
            latitude_cut_deg=45,
            project_votes=0,
        ),
    )
