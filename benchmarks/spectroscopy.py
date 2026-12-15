"""The Specutils quickstart, an observed solar baseline fit and its Jacobian."""

import hashlib
import io
import json
import warnings
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

GUIDE = "specutils_quickstart"
FIT = "solar_continuum"
JAC = "solar_jacobian"
SPECTRA = {
    GUIDE: "Specutils SDSS quickstart with two PNG plots and H-alpha equivalent width",
    FIT: "Remove a cubic baseline from normalized IAG solar flux with TRFLSQFitter",
    JAC: "One unweighted cubic Chebyshev Jacobian on the same IAG spectral coordinates",
}
SIZES = dict(smoke=1024, medium=32768, large=262144, super=4057462)
MANUAL = "de9b265529223f006983d32dc57444ee2d783aea109ae5d9debaa7eb996e62a0"
SLICE = "f810f54d623dede8bcb5ae7161486eb845d06a6952e0abf712954c5b483061db"
SDSS = "6956775a6d003ffe13c9dd75d5e961209720b4ca7af057b8c9fb4a391337212c"
ATLAS = "982f72b71d2f48c657cb799d1058cc12a9735b0d9141e44a2084ca6f1a17b88b"
URL = "https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits"


def estimate(case, tier):
    if case == GUIDE:
        if tier != "medium":
            raise ValueError("the Specutils guide has one original medium input")
        return 820, False
    if tier not in SIZES:
        raise ValueError("requested size exceeds the observed solar atlas")
    n = SIZES[tier]
    return 670 + (660 if case == FIT else 430) * n / 2**20, n > 100000


def _verified(path, label, size, sha):
    if path is None:
        raise ValueError(f"missing {label}")
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"invalid {label}")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"incorrect {label} SHA-256")
    return raw


def _statements(path):
    # Check the entire file before extracting any executable text.
    raw = _verified(path, "--specutils-guide", 7566, MANUAL)
    excerpt = b"".join(raw.splitlines(keepends=True)[82:145])
    if hashlib.sha256(excerpt).hexdigest() != SLICE:
        raise ValueError("Specutils excerpt changed")
    units = []
    for line in excerpt.decode().splitlines(keepends=True):
        if line.startswith("    >>> ") and not line.startswith("    >>> #"):
            units.append(line[8:])
        elif line.startswith("    ... "):
            units[-1] += line[8:]
    if len(units) != 24 or not units[-1].startswith("equivalent_width("):
        raise ValueError("Specutils selection changed")
    # Keep the final expression's result for comparison.
    compiled = [
        compile(code, f"<specutils-{i}>", "eval" if i == 23 else "exec")
        for i, code in enumerate(units)
    ]
    return compiled, hashlib.sha256("".join(units).encode()).hexdigest()


def _bytes(data):
    import numpy as np

    return np.frombuffer(data, dtype=np.uint8)


class _Observation:
    def __init__(self):
        self.meta = {}
        self.products = {}

    def add(self, label, value):
        import numpy as np

        a = np.asarray(value)
        if a.dtype.kind not in "fibu":
            raise ValueError(f"unexpected observation {label}")
        self.meta[label] = [
            type(value).__module__,
            type(value).__qualname__,
            str(getattr(value, "unit", None)),
            a.dtype.str,
            a.shape,
            a.strides,
            a.flags.writeable,
            a.flags.owndata,
        ]
        self.products[label] = np.ascontiguousarray(a).reshape(-1).view(np.uint8)

    def finish(self):
        self.products["state"] = _bytes(json.dumps(self.meta, allow_nan=False).encode())
        return self.products


def _guide(units, cache):
    from astropy.config.paths import set_temp_cache
    from astropy.utils.data import conf
    from matplotlib import pyplot as plt
    from matplotlib.units import registry

    if plt.get_fignums():
        raise RuntimeError("run the guide without pre-existing figures")
    obs = _Observation()
    ns, out, err = {}, io.StringIO(), io.StringIO()
    registry_before = registry.copy()
    obs.meta["steps"] = []
    try:
        with (
            set_temp_cache(cache),
            conf.set_temp("allow_internet", False),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            for i, code in enumerate(units):
                if i in (0, 15):
                    plt.close("all")
                if i == 23:
                    ew = eval(code, ns)
                    obs.add("equivalent_width", ew)
                else:
                    exec(code, ns)
                if i in (13, 23):
                    label = "raw" if i == 13 else "normalized"
                    buf = io.BytesIO()
                    ns["f"].savefig(buf, format="png", dpi=100)
                    obs.products[label + ".png"] = _bytes(buf.getvalue())
                    ax = ns["ax"]
                    obs.meta[label + ".axes"] = [ax.get_xlim(), ax.get_ylim(), len(ax.lines)]
                obs.meta["steps"].append([list(ns), plt.get_fignums(), out.tell(), err.tell()])
    finally:
        plt.close("all")
        registry.clear()
        registry.update(registry_before)
    obs.products["stdout"] = _bytes(out.getvalue().encode())
    obs.products["stderr"] = _bytes(err.getvalue().encode())
    obs.add("lamb", ns["lamb"])
    obs.add("flux", ns["flux"])
    for name in ("spec", "cont_norm_spec"):
        s = ns[name]
        obs.add(name + ".flux", s.flux)
        obs.add(name + ".spectral_axis", s.spectral_axis)
        obs.meta[name] = [
            type(s).__qualname__,
            type(s.wcs).__qualname__,
            type(s.uncertainty).__qualname__,
            type(s.mask).__qualname__,
        ]
    if ns["filename"] != URL or len(ns["lamb"]) != 3827:
        raise ValueError("unexpected spectrum")
    return obs.finish()


def _solar(path, tier):
    import numpy as np

    raw = _verified(path, "--solar-atlas", 168904949, ATLAS)
    data = np.loadtxt(io.BytesIO(raw), usecols=(0, 1))
    if data.shape != (SIZES["super"], 2):
        raise ValueError("unexpected atlas layout")
    n = SIZES[tier]
    start = (len(data) - n) // 2
    band = data[start : start + n]
    wn = band[:, 0]
    if not np.all(np.diff(wn) > 0) or not np.isfinite(band).all():
        raise ValueError("invalid solar samples")
    x = 2.0 * (wn - wn[0]) / (wn[-1] - wn[0]) - 1.0
    y = band[:, 1].copy()
    x.flags.writeable = y.flags.writeable = False
    return x, y, dict(start=start, wavenumber_cm_inverse=[float(wn[0]), float(wn[-1])])


def _fit(x, y):
    from astropy.modeling import fitting, models

    fitter = fitting.TRFLSQFitter()
    with warnings.catch_warnings(record=True) as events:
        warnings.simplefilter("always")
        model = fitter(models.Chebyshev1D(3), x, y)
    obs = _Observation()
    obs.meta["warnings"] = [(w.category.__name__, str(w.message)) for w in events]
    info = fitter.fit_info
    if not info.success or not info.njev:
        raise RuntimeError("solar fit did not converge")
    obs.meta["solver"] = [int(info.nfev), int(info.njev), int(info.status), str(info.message)]
    for key in ("fun", "jac", "grad", "cost", "optimality", "param_cov", "active_mask"):
        obs.add(key, info[key])
    obs.add("coefficients", model.parameters)
    obs.add("residual", y - model(x))
    return obs.finish()


@contextmanager
def _numpy_assembly():
    """Algorithm control for the known unweighted cubic calls in these recipes."""
    import numpy as np
    from astropy.modeling import models
    from astropy.modeling.fitting import _NonLinearLSQFitter as base

    old = vars(base)["_wrap_deriv"]
    calls = []

    def assemble(params, model, weights, x, y, z=None, fit_param_indices=None):
        if (
            type(model) is not models.Chebyshev1D
            or model.degree != 3
            or model.has_fixed
            or model.has_tied
            or weights is not None
            or z is not None
            or fit_param_indices is not None
        ):
            raise RuntimeError("unexpected NumPy control call")
        calls.append(len(x))
        return np.multiply(1.0, model.fit_deriv(x, *params), order="C")

    base._wrap_deriv = staticmethod(assemble)
    try:
        yield calls
    finally:
        base._wrap_deriv = old


def build_spectroscopy(name, tier, guide, spectrum, atlas):
    import astropy
    import numpy as np
    from astropy.modeling import fitting, models

    import rastropy as r

    from .workloads import Workload

    estimate(name, tier)
    meta = dict(scope_inside_clock=True, project_votes=0, degree=3, astropy=astropy.__version__)
    resources = None
    if name == GUIDE:
        import matplotlib
        import specutils
        from astropy.config.paths import set_temp_cache
        from astropy.utils.data import import_file_to_cache

        units, code_sha = _statements(guide)
        data = _verified(spectrum, "--sdss-spectrum", 604800, SDSS)
        resources = TemporaryDirectory()
        cache = resources.name
        staged = Path(cache) / "spectrum.fits"
        staged.write_bytes(data)
        with set_temp_cache(cache):
            import_file_to_cache(URL, staged)
        n = 3827
        meta.update(
            guide_sha256=MANUAL,
            slice_sha256=SLICE,
            code_sha256=code_sha,
            spectrum_sha256=SDSS,
            units=len(units),
            plots=2,
            specutils=specutils.__version__,
            matplotlib=matplotlib.__version__,
        )

        def reference():
            return _guide(units, cache)
    else:
        x, y, selection = _solar(atlas, tier)
        n = len(x)
        meta.update(atlas_sha256=ATLAS, **selection)
        if name == FIT:

            def reference():
                return _fit(x, y)
        else:
            model = models.Chebyshev1D(3)
            model.sync_constraints = False
            params = model.parameters

            def reference():
                result = fitting._NonLinearLSQFitter._wrap_deriv(params, model, None, x, y)
                if not result.flags.owndata or not result.flags.c_contiguous:
                    raise ValueError("unexpected Jacobian layout")
                return result.view(np.uint8)

    def expected(out):
        if name == GUIDE:
            return 5
        if name == FIT:
            return json.loads(out["state"].tobytes())["solver"][1]
        return 1

    def candidate():
        with r.accelerate_polynomial_fits() as ctx:
            out = reference()
        if ctx.matrices != expected(out) or ctx.fallbacks or ctx.weighted or not ctx.restored:
            raise RuntimeError("incomplete polynomial dispatch")
        return out

    def control():
        with _numpy_assembly() as calls:
            out = reference()
        if calls != [n] * expected(out):
            raise RuntimeError("incorrect NumPy control dispatch")
        return out

    return Workload(
        name,
        reference,
        candidate,
        n,
        rtol=0,
        atol=0,
        description=SPECTRA[name],
        category="spectroscopy",
        resources=resources,
        controls={"numpy": control},
        fixture_metadata=meta,
    )
