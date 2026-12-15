"""Repeated public FlatLambdaCDM construction and angular distances."""

import hashlib

CASE = "cosmology_proposals"
DESCRIPTION = "FlatLambdaCDM inference proposals and angular distances for three lenses"
SIZES = dict(smoke=4, medium=64, large=1_024, super=17_940, huge=50_000, extreme=100_000)


def estimate(tier):
    # _sample disables cyclic GC until a sample returns. Bound methods retain
    # models until collection. Leave headroom for the process and model caches.
    n = SIZES[tier]
    return 400 + n / 8, n >= 1024


def build_model_grid(tier, seed):
    import astropy.units as u
    import numpy as np
    from astropy.cosmology import FlatLambdaCDM

    from rastropy import reuse_density_units
    from rastropy.cosmology import FlatLambdaCDM as Local

    from .workloads import Workload

    n = SIZES[tier]
    rng = np.random.default_rng(seed)
    # Independent proposals inside the lensing example's prior bounds.
    params = rng.uniform([1.0, 0.0], [200.0, 1.0], (n, 2))
    lenses = np.array([0.8, 0.3, 0.5])
    params.flags.writeable = lenses.flags.writeable = False
    density = u.g / u.cm**3

    def evaluate(cls):
        values = np.empty((n, 5), dtype=np.float64)
        for i, (h, om) in enumerate(params):
            model = cls(H0=h, Om0=om)
            values[i, 0] = model.critical_density0.to_value(density)
            values[i, 1] = model.Ode0
            values[i, 2:] = model.angular_diameter_distance(lenses).to_value(u.Mpc)
        if not np.isfinite(values).all():
            raise ValueError("Nonfinite proposal result")
        # Byte comparison includes signed zeros and every significand bit.
        return values.view(np.uint8)

    def scoped():
        with reuse_density_units() as audit:
            result = evaluate(FlatLambdaCDM)
        stats = audit.snapshot()
        if (
            stats["hits"] != n - 1
            or stats["searches"] != 1
            or stats["fallbacks"]
            or not stats["restored"]
            or stats["active"]
        ):
            raise RuntimeError(f"Expected one CGS search and {n - 1} reuses, got {stats}")
        return result

    return Workload(
        CASE,
        lambda: evaluate(FlatLambdaCDM),
        scoped,
        n,
        rtol=0,
        atol=0,
        category="cosmology",
        description=DESCRIPTION,
        controls={"local_import": lambda: evaluate(Local)},
        fixture_metadata={
            "rows": n,
            "sha256": hashlib.sha256(params).hexdigest(),
            "parameter_columns": ["H0_km_s_Mpc", "Om0"],
            "redshifts": lenses.tolist(),
            "result_columns": ["density_g_cm3", "Ode0", "DA_Mpc_0.8", "DA_Mpc_0.3", "DA_Mpc_0.5"],
            "comparison": "native float64 viewed as bytes",
            "scope_inside_clock": True,
            "expected_unit_reuses": n - 1,
            "observations": False,
            "project_votes": 0,
        },
    )
