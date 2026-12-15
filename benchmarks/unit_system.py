"""Separate the price of fresh SI/CGS searches from cosmology on survey arrays."""

import hashlib
from pathlib import Path

from .prepare_sdss_dr7 import EXPECTED_ROWS, parse

GRID = "critical_density_grid"
NEBULA = "gammapy_pwn"
SYSTEM_CASES = {
    NEBULA: "Gammapy PWN collision solver, radius and magnetic field tracks",
    "unit_search_si": "Fresh solar-mass density units expressed in SI",
    "unit_search_cgs": "Fresh solar-mass density units expressed in CGS",
    GRID: "Critical densities for an ensemble of evolving dark-energy models",
}
# Searches, model proposals, redshifts per model. The last three survey
# tiers use every catalog redshift, varying the number of distinct proposals.
SIZES = {
    "smoke": (4, 4, 16),
    "medium": (64, 32, 3125),
    "large": (256, 64, 15625),
    "super": (1024, 96, EXPECTED_ROWS),
    "huge": (4096, 960, EXPECTED_ROWS),
    "extreme": (16384, 9600, EXPECTED_ROWS),
}
SDSS_SHA = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
TRACKS = {
    "smoke": (2, 64),
    "medium": (8, 12500),
    "large": (16, 62500),
    "super": (32, 312500),
    "huge": (128, 781250),
    "extreme": (512, 1953125),
}


def estimate(case, tier):
    if case == NEBULA:
        models, ages = TRACKS[tier]
        return 560 + models * ages * 128 / 2**20, models >= 32
    searches, models, width = SIZES[tier]
    if case == GRID:
        # Include full output pairs and headroom for validation temporaries.
        return 480 + models * width * 96 / 2**20, models >= 96
    return 384 + searches / 32, searches >= 1024


def _scoped(evaluate, count):
    from rastropy import reuse_unit_systems

    with reuse_unit_systems() as scope:
        result = evaluate()
    if scope.snapshot() != dict(
        hits=count - 1, searches=1, fallbacks=0, active=False, restored=True, entries=0
    ):
        raise RuntimeError(f"Expected one unit search and {count - 1} hits, got {scope.snapshot()}")
    return result


def build_system(case, tier, seed, catalog=None):
    import astropy.units as u
    import numpy as np

    from .workloads import Workload

    searches, models, width = SIZES[tier]
    info = dict(scope_inside_clock=True, project_votes=0, observations=False)
    if case == NEBULA:
        if catalog is not None:
            raise ValueError("Gammapy tracks do not read catalog data")
        return _nebula(tier, seed, info)
    if case != GRID:
        if catalog is not None:
            raise ValueError("unit searches do not read catalog data")
        system = case.removeprefix("unit_search_")
        info.update(system=system, calls=searches, input="solMass / kpc3", operation_only=True)

        def convert(hoist=False):
            result = np.empty(searches)
            common = u.solMass / u.kpc**3 if hoist else None
            for i in range(searches):
                unit = common if hoist else u.solMass / u.kpc**3
                result[i] = getattr(unit, system).scale
            return result.view("u1")

        return Workload(
            case,
            convert,
            lambda: _scoped(convert, searches),
            searches,
            category="units",
            rtol=0,
            atol=0,
            description=SYSTEM_CASES[case],
            controls={"hoist_unit": lambda: convert(True)},
            fixture_metadata=info,
        )

    from astropy.cosmology import w0waCDM

    rng = np.random.default_rng(seed)
    params = rng.uniform([55.0, 0.2, 0.59, -1.2, -0.3], [90.0, 0.4, 0.79, -0.8, 0.3], (models, 5))
    if catalog is None:
        z = rng.uniform(0.0, 5.0, width)
    else:
        redshifts, _ = parse(Path(catalog), SDSS_SHA)
        z = redshifts[:width].astype(np.float64)
        info.update(observations=True, source_sha256=SDSS_SHA, selection="file-order prefix")
    params.flags.writeable = z.flags.writeable = False
    info.update(
        models=models,
        redshifts=width,
        unit="g / cm3",
        parameter_columns=["H0", "Om0", "Ode0", "w0", "wa"],
        parameters_sha256=hashlib.sha256(params).hexdigest(),
        redshifts_sha256=hashlib.sha256(z).hexdigest(),
        comparison="every float64 as eight bytes",
        generated_models=True,
    )

    def evaluate():
        values = np.empty((models, width))
        for row, (h, om, ode, w0, wa) in zip(values, params, strict=True):
            model = w0waCDM(h, om, ode, w0=w0, wa=wa)
            rho = model.critical_density(z)
            if rho.unit != u.g / u.cm**3 or rho.dtype != np.float64:
                raise ValueError("unexpected density representation")
            row[:] = rho.value
        if not np.isfinite(values).all():
            raise ValueError("nonfinite critical density")
        return values.view("u1")

    return Workload(
        case,
        evaluate,
        lambda: _scoped(evaluate, models),
        models * width,
        category="cosmology",
        rtol=0,
        atol=0,
        description=SYSTEM_CASES[case],
        fixture_metadata=info,
    )


def _nebula(tier, seed, info):
    import astropy.units as u
    import gammapy
    import numpy as np
    from gammapy.astro.source import PWN, Pulsar, SNRTrueloveMcKee

    from rastropy import reuse_unit_systems

    from .workloads import Workload

    if gammapy.__version__ != "2.2":
        raise ValueError("Use the locked Gammapy 2.2 consumer environment")
    models, width = TRACKS[tier]
    energies = np.random.default_rng(seed).uniform(0.85e51, 1.15e51, models)
    ages = np.geomspace(1.0, 1e5, width) * u.yr
    energies.flags.writeable = ages.flags.writeable = False
    info.update(
        gammapy=gammapy.__version__,
        models=models,
        ages_per_model=width,
        energies_erg_sha256=hashlib.sha256(energies).hexdigest(),
        ages_yr_sha256=hashlib.sha256(ages.value).hexdigest(),
        columns=["collision_yr", "radius_cm[age]", "field_G[age]"],
        comparison="every float64 as eight bytes",
        fresh_solvers=True,
    )

    def track():
        values = np.empty((models, 1 + width * 2))
        for row, e in zip(values, energies, strict=True):
            model = PWN(pulsar=Pulsar(), snr=SNRTrueloveMcKee(e_sn=e * u.erg))
            radius = model.radius(ages)
            collision = model._collision_time
            field = model.magnetic_field(ages)
            if model._collision_time is not collision or collision.shape != (1,):
                raise RuntimeError("unexpected Gammapy collision cache")
            row[0] = collision.to_value(u.yr).item()
            row[1 : width + 1] = radius.to_value(u.cm)
            row[width + 1 :] = field.to_value(u.G)
        if not np.isfinite(values).all() or np.any(values <= 0):
            raise ValueError("invalid nebula track")
        return values.view("u1")

    def scoped():
        with reuse_unit_systems() as scope:
            result = track()
        audit = scope.snapshot()
        # The number of fsolve iterations depends on explosion energy.
        if (
            audit["searches"] != 1
            or audit["fallbacks"]
            or audit["hits"] < models * 4
            or not audit["restored"]
            or audit["active"]
            or audit["entries"]
        ):
            raise RuntimeError(f"Expected solver reuse for every nebula, got {audit}")
        return result

    return Workload(
        NEBULA,
        track,
        scoped,
        models * width,
        category="units",
        rtol=0,
        atol=0,
        description=SYSTEM_CASES[NEBULA],
        fixture_metadata=info,
    )
