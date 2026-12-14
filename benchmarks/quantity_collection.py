"""Original-class Quantity collection workflows with raw-array controls."""

import hashlib
from pathlib import Path

from .sky_search import SDSS_ROWS, SDSS_SHA

SURVEY = {
    "quantity_sdss": "Convert prepared SDSS DR7 scalar longitudes to one radian array",
    "quantity_sdss_from_values": "Build SDSS scalar measurements and convert to radians",
}
QUANTITY_CASES = SURVEY | {
    "quantity_flux": "Assemble alternating Jy and mJy photometry into a Jy catalog",
    "quantity_spectra": "Stack calibrated float32 spectra in Jy and mJy into a spectral batch",
}
# Number of independent measurements and number of channels per spectrum.
SCALARS = dict(smoke=512, medium=16_384, large=131_072, super=524_288)
SPECTRA = dict(smoke=(128, 16), medium=(4096, 64), large=(32768, 64), super=(131072, 128))


def estimate(case, tier):
    if case in SURVEY:
        return 800, False
    if case == "quantity_flux":
        return 350 + SCALARS[tier] * 2700 / 2**20, tier in {"large", "super"}
    n, width = SPECTRA[tier]
    return 350 + n * (2400 + width * 40) / 2**20, tier in {"large", "super"}


def build_quantities(case, tier, seed, path=None):
    import numpy as np
    from astropy import units as u

    from rastropy import accelerate_quantities

    from .workloads import Workload

    observed = case in SURVEY
    prepare = case == "quantity_sdss_from_values"
    spectra = case == "quantity_spectra"
    if observed:
        if tier != "medium" or path is None:
            raise ValueError("use --sdss-dr7 and --tier medium for the complete survey")
        source = Path(path)
        if (
            not 0 < source.stat().st_size <= 16 << 20
            or hashlib.sha256(source.read_bytes()).hexdigest() != SDSS_SHA
        ):
            raise ValueError("requires the pinned SDSS DR7 quasar catalogue")
        raw = np.loadtxt(source, skiprows=80, usecols=1)
        if raw.shape != (SDSS_ROWS,) or not np.all((raw >= 0) & (raw < 360)):
            raise ValueError("invalid SDSS right ascensions")
        values = None if prepare else list(u.Quantity(raw, u.deg))

        def original():
            measurements = list(u.Quantity(raw, u.deg)) if prepare else values
            return u.Quantity(measurements).to(u.rad)

        def vectorized():
            return u.Quantity(raw, u.deg).to(u.rad)

    else:
        if path is not None or case not in QUANTITY_CASES:
            raise ValueError("generated Quantity cases cannot take a survey file")
        shape = SPECTRA[tier] if spectra else (SCALARS[tier],)
        rng = np.random.default_rng(seed)
        raw = rng.lognormal(-3, 0.8, shape).astype("f4" if spectra else "f8")
        raw[1::2] *= 1000
        values = [u.Quantity(value, u.mJy if i % 2 else u.Jy) for i, value in enumerate(raw)]

        def original():
            return np.stack(values) if spectra else u.Quantity(values)

        def vectorized():
            result = raw.copy()
            result[1::2] = u.Quantity(raw[1::2], u.mJy, copy=False).to_value(u.Jy)
            return u.Quantity(result, u.Jy, copy=False)

    def candidate():
        # Include installation and removal of the scope in every timed call.
        with accelerate_quantities():
            return original()

    return Workload(
        case,
        original,
        candidate,
        int(raw.size),
        rtol=0,
        atol=0,
        category="units",
        description=QUANTITY_CASES[case],
        controls={"from_numeric_array": vectorized},
        fixture_metadata=dict(
            observations=observed,
            measurements=len(raw),
            shape=list(raw.shape),
            dtype=raw.dtype.str,
            input_sha256=hashlib.sha256(raw.tobytes()).hexdigest(),
            scalar_creation_in_clock=prepare,
            scope_in_clock=True,
            file_read_in_clock=False,
            project_votes=0,
        ),
    )
