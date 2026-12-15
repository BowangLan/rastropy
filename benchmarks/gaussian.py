"""Model evaluations and whole, ordered source catalogs on an equal-area raster."""

import hashlib
from pathlib import Path

from .sky_search import SDSS_ROWS, SDSS_SHA

GRID = "gaussian_grid"
CATALOG = "gaussian_catalog"
GUIDE = "photutils_aperture"
GAUSSIANS = {
    GRID: "Evaluate an elliptical Gaussian2D model at every pixel",
    CATALOG: "Photutils Gaussian source-density image including model placement",
    GUIDE: "Photutils local background and aperture photometry with four renders",
}
# Rows, columns and sources. The largest observed catalog has no resampling.
SIZES = {
    "smoke": (32, 64, 12),
    "medium": (256, 512, 1024),
    "large": (768, 1536, 8192),
    "super": (2304, 4608, SDSS_ROWS),
    "huge": (8192, 16384, 500_000),
    "extreme": (24576, 49152, 1_000_000),
}


def estimate(case, tier):
    if case == GUIDE:
        return 700, False
    ny, nx, n = SIZES[tier]
    extra = n * 1400 if case == CATALOG else 0
    return 410 + (ny * nx * 96 + extra) / 2**20, case == CATALOG and n > 1024


def _positions(source, n, seed):
    import numpy as np

    if source is None:
        rng = np.random.default_rng(seed)
        return rng.uniform(0, 360, n), np.rad2deg(np.arcsin(rng.uniform(-1, 1, n)))
    path = Path(source)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != 13439196:
        raise ValueError("expected the pinned SDSS DR7 catalog")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SDSS_SHA:
        raise ValueError("SDSS catalog digest differs")
    if n > SDSS_ROWS:
        raise ValueError("requested more sources than the SDSS catalog")
    import gzip
    import io

    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        ra, dec = np.loadtxt(stream, skiprows=80, usecols=(1, 2), unpack=True)
    if (
        len(ra) != SDSS_ROWS
        or not np.all((ra >= 0) & (ra <= 360))
        or not np.all((dec >= -90) & (dec <= 90))
    ):
        raise ValueError("invalid SDSS positions")
    return ra[:n], dec[:n]


def build_gaussian(case, tier, seed, source, guide):
    import numpy as np
    from astropy.modeling.models import Gaussian2D

    from rastropy import accelerate_gaussians

    from .workloads import Workload

    if source is not None and case != CATALOG:
        raise ValueError("only the Gaussian catalog accepts SDSS data")
    if case == GUIDE:
        from .photutils_aperture import build_aperture

        return build_aperture(tier, guide)
    ny, nx, n = SIZES[tier]
    info = dict(
        image_shape=[ny, nx],
        scope_inside_clock=True,
        project_votes=0,
        observations=source is not None,
        comparison="all output pixel bytes",
    )
    if case == GRID:
        model = Gaussian2D(25.0, nx / 2 + 0.1, ny / 2 - 0.2, nx / 7, ny / 9, 0.37)
        y, x = np.indices((ny, nx), dtype=np.float64)
        x.flags.writeable = y.flags.writeable = False

        def calculate():
            return model(x, y)
    else:
        import photutils
        from astropy.table import QTable
        from photutils import datasets

        ra, dec = _positions(source, n, seed)
        # Cylindrical equal area, RA increasing to the left. The kernel is
        # defined on this pixel grid, with hard edges and no wrap at RA=0.
        table = QTable(
            {
                "id": np.arange(n, dtype=np.int64),
                "x_mean": (1.0 - ra / 360.0) * nx - 0.5,
                "y_mean": (1.0 + np.sin(np.deg2rad(dec))) * (0.5 * ny) - 0.5,
            }
        )
        model = Gaussian2D(amplitude=1.0, x_stddev=1.1, y_stddev=1.1)
        info.update(
            photutils=photutils.__version__,
            sources=n,
            weight="unit peak",
            sigma_pixels=1.1,
            bbox_factor=4.0,
            selection="file-order prefix" if source else "generated",
            ra_dec_sha256=hashlib.sha256(np.column_stack((ra, dec))).hexdigest(),
            archive_sha256=SDSS_SHA if source else None,
        )

        def calculate():
            return datasets.make_model_image(
                (ny, nx), model, table, x_name="x_mean", y_name="y_mean", bbox_factor=4.0
            )

    def evaluate():
        out = calculate()
        if (
            type(out) is not np.ndarray
            or out.shape != (ny, nx)
            or out.dtype != np.float64
            or not np.isfinite(out).all()
            or not out.max() > 0
        ):
            raise ValueError("invalid image")
        return out.view("u1")

    def scoped():
        with accelerate_gaussians(photutils=case == CATALOG) as scope:
            result = evaluate()
        if scope.snapshot() != dict(
            images=int(case == CATALOG),
            grids=int(case == GRID),
            fallbacks=0,
            active=False,
            restored=True,
        ):
            raise RuntimeError(f"Expected one native Gaussian call, got {scope.snapshot()}")
        return result

    return Workload(
        case,
        evaluate,
        scoped,
        ny * nx,
        rtol=0,
        atol=0,
        category="modeling",
        description=GAUSSIANS[case],
        fixture_metadata=info,
    )
