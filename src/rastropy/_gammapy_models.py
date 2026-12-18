"""Propagate a shared scale variance during Gammapy's Datasets.models lookup."""

from contextlib import contextmanager
from functools import wraps
from types import FunctionType

import numpy as np
from gammapy.datasets import Datasets, SpectrumDatasetOnOff
from gammapy.datasets import core as datasets_core
from gammapy.modeling import Parameter, Parameters
from gammapy.modeling.covariance import Covariance
from gammapy.modeling.models import ScaleSpectralModel, SkyModel
from gammapy.modeling.models.core import DatasetModels

from . import _gammapy_covariance as blocks
from . import _gammapy_fits as fits
from . import _gammapy_sensitivity as sensitivity
from ._config import record_dispatch

_MODELS = Datasets.models
_INSTALLED = None
_OP = "gammapy.Datasets.models"
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in (
        (Datasets, ("__iter__", "__getitem__")),
        (SpectrumDatasetOnOff, ("models",)),
        (DatasetModels, ("__init__", "covariance", "parameters", "__getitem__")),
        (SkyModel, ("parameters", "covariance", "_models")),
        (ScaleSpectralModel, ("parameters", "covariance")),
        (Parameters, ("__init__", "__eq__")),
        (Parameter, ("error", "_set_quantity_str_float")),
        (np, ("sqrt", "nan_to_num", "array")),
    )
    for name in names
)
_STACK = vars(Parameters)["from_stack"]


def _scalar(cov, parameter, *, parent=False):
    if type(cov) is not Covariance:
        return None
    pars = blocks._parameters(vars(cov).get("parameters"))
    if pars is None or len(pars) != 1 or pars[0] is not parameter:
        return None
    # Never materialize a lazy covariance on a path that could decline.
    a = vars(cov).get("_data")
    if (
        type(a) is np.ndarray
        and a.shape == (1, 1)
        and a.flags.owndata
        and a.flags.aligned
        and a.flags.writeable
    ):
        if a.dtype is blocks._DTYPE and abs(float(a[0, 0])) <= 1e200:
            return a
        # A new ScaleSpectralModel starts with error=0 (an integer).
        # Its parent retains that dtype even after the first lookup has
        # converted both children to double via Covariance(data=...).
        if parent and a.dtype == np.dtype("int64") and a[0, 0] == 0:
            return a
    return None


def _lookup(ds):
    if type(ds) is not Datasets or ds._penalties is not None or ds._covariance is None:
        return None
    rows = ds._datasets
    if type(rows) is not list or not 1 <= len(rows) <= 1024:
        return None
    sky = None
    for row in rows:
        if type(row) is not SpectrumDatasetOnOff or type(row._models) is not DatasetModels:
            return None
        models = row._models._models
        if type(models) is not list or len(models) != 1 or type(models[0]) is not SkyModel:
            return None
        if sky is not None and models[0] is not sky:
            return None
        sky = models[0]
    spectral = sky.spectral_model
    if (
        type(spectral) is not ScaleSpectralModel
        or sky.spatial_model is not None
        or sky.temporal_model is not None
        or type(spectral.norm) is not Parameter
        or len(spectral.default_parameters) != 1
        or spectral.default_parameters[0].name != "norm"
    ):
        return None
    p = spectral.norm
    if (
        type(p.error) is not float
        or not abs(p.error) <= 1e100
        or "_set_quantity_str_float" in vars(p)
    ):
        return None
    parent = _scalar(ds._covariance, p, parent=True)
    first = _scalar(sky._covariance, p)
    second = _scalar(spectral._covariance, p)
    if (
        parent is None
        or first is None
        or second is None
        or parent[0, 0] < 0.0
        or parent is first
        or parent is second
        or first is second
    ):
        return None
    # Gammapy constructs a fresh stack, then replaces its lazy diagonal
    # with a borrowed reference to the parent matrix. Retain both fields.
    result = DatasetModels([sky])
    result._covariance = Covariance(Parameters([p]))
    result._covariance.data = parent
    values = parent if parent.dtype is blocks._DTYPE else parent.astype(np.float64)
    new_sky = blocks._EXTRACT(values, [0])
    new_spectral = blocks._EXTRACT(values, [0])
    if new_sky is None or new_spectral is None:
        return None
    error = np.sqrt(values[0, 0])
    # The getter synchronizes old arrays with the incoming error *before*
    # it replaces them. References held across the lookup observe this.
    variance = result._covariance._variance[0]
    second[0, 0] = variance
    first[0, 0] = variance
    sky._covariance.data = new_sky
    spectral._covariance.data = new_spectral
    p.error = error
    return result


@contextmanager
def scope(active):
    global _INSTALLED
    if (
        Datasets.models is not _MODELS
        or type(_MODELS) is not property
        or type(_MODELS.fget) is not FunctionType
        or _MODELS.fget.__globals__ is not vars(datasets_core)
        or _MODELS.fget.__code__.co_qualname != "Datasets.models"
        or datasets_core.DatasetModels is not DatasetModels
        or not sensitivity._profile()
    ):
        yield
        return

    @wraps(_MODELS.fget)
    def get(ds):
        if (
            Datasets.models is replacement
            and active()
            and np.geterr() == blocks._ERRORS
            and np.geterrcall() is None
            and vars(Parameters).get("from_stack") is _STACK
            and all(getattr(obj, name, None) is f for obj, name, f in _BINDINGS)
        ):
            lookup = getattr(fits._TRIALS.get(), "lookup", None)
            if lookup is not None:
                result = lookup(ds)
                if result is not None:
                    record_dispatch(_OP, "rust", "joint spectrum")
                    return result
            result = _lookup(ds)
            if result is not None:
                record_dispatch(_OP, "rust", "shared variance")
                return result
            record_dispatch(_OP, "gammapy", "reference")
        return _MODELS.fget(ds)

    replacement = _MODELS.getter(get)
    try:
        _INSTALLED = replacement
        Datasets.models = replacement
        yield
    finally:
        _INSTALLED = None
        if Datasets.models is replacement:
            Datasets.models = _MODELS
