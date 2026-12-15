"""Integration with the original Photutils 3.1.1 renderer, including edge cropping."""

import warnings
from contextvars import Context

import astropy.units as u
import numpy as np
import pytest
from astropy.modeling.models import Gaussian2D, Moffat2D
from astropy.table import Column, MaskedColumn, QTable, Table

import rastropy as r

datasets = pytest.importorskip("photutils.datasets")
from photutils.datasets import examples, images  # noqa: E402

NAMES = dict(x_name="x_mean", y_name="y_mean")


def catalog(n=67, cls=QTable):
    rng = np.random.default_rng(n)
    return cls(
        dict(
            id=np.arange(n),
            x_mean=rng.uniform(-13.0, 100.0, n),
            y_mean=rng.uniform(-13.0, 80.0, n),
            amplitude=rng.uniform(-2.0, 100.0, n),
            x_stddev=rng.uniform(0.5, 3.2, n),
            y_stddev=rng.uniform(0.5, 3.2, n),
            theta=rng.uniform(-7.0, 7.0, n),
            local_bkg=rng.uniform(-5.0, 5.0, n),
        )
    )


def record(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            image = call()
        except Exception as exc:
            outcome = (type(exc), exc.args)
        else:
            output = image.value if isinstance(image, u.Quantity) else image
            outcome = (
                type(image),
                getattr(image, "unit", None),
                output.dtype.str,
                output.shape,
                output.strides,
                output.flags.owndata,
                output.flags.writeable,
                output.tobytes(),
            )
        return outcome, [(w.category, str(w.message)) for w in seen]


def state(model, table):
    return (
        tuple(vars(model)),
        model.parameters.tobytes(),
        tuple(
            (k, type(c), c.dtype.str, c.shape, c.tobytes(), c.unit)
            for k, c in table.columns.items()
        ),
    )


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("shape", [(71, 92), 83, (1, 1)])
@pytest.mark.parametrize(
    "options",
    [
        {},
        dict(bbox_factor=6.0),
        dict(model_shape=7),
        dict(model_shape=(12, 9)),
        dict(model_shape=(10, 2)),
    ],
)
def test_exact_catalog_and_input_state(cls, shape, options):
    model = Gaussian2D()
    table = catalog(cls=cls)

    def render():
        return datasets.make_model_image(shape, model, table, **NAMES, **options)

    before = state(model, table)
    reference = record(render)
    assert not reference[1] and reference[0][0] is np.ndarray
    assert before == state(model, table)
    with r.capture_dispatch() as trace, r.accelerate_gaussians(photutils=True) as audit:
        assert record(render) == reference
        one, two = render(), render()
        assert not np.shares_memory(one, two)
        assert state(model, table) == before
    assert trace["photutils.datasets.make_model_image", "rust", "ordered Gaussian stamps"] == 3
    assert audit.images == 3 and audit.fallbacks == 0 and audit.restored


@pytest.mark.parametrize("func", [datasets.make_100gaussians_image, datasets.make_4gaussians_image])
@pytest.mark.parametrize("noise", [True, False])
def test_published_scientific_fixtures(func, noise):
    expected = func(noise=noise)
    with r.accelerate_gaussians(photutils=True) as audit:
        image = func(noise=noise)
    assert image.tobytes() == expected.tobytes()
    assert audit.images == 1 and audit.restored


@pytest.mark.parametrize("shape", [None, (6, 7), (9, 8)])
def test_translation_rounding_and_overlaps(shape):
    x = np.array([-11.0, -5.0, -4.5, -0.0, 0.5, 1.0, 7.0, 7.5, 12.0, 14.0, 18.0, 20.0])
    points = np.stack([np.nextafter(x, -np.inf), x, np.nextafter(x, np.inf)]).ravel()
    table = Table(dict(x_mean=points, y_mean=points[::-1].copy()))
    model = Gaussian2D(amplitude=1.25, x_stddev=1.0, y_stddev=1.5)

    def render():
        return images.make_model_image((11, 15), model, table, model_shape=shape, **NAMES)

    reference = record(render)
    with r.accelerate_gaussians(photutils=True) as audit:
        assert record(render) == reference
    assert audit.images == 1 and reference[0][0] is np.ndarray


def test_order_local_background_and_recalculation():
    table = Table(
        dict(
            x_mean=[1.0, 1.0, 1.0],
            y_mean=[2.0, 2.0, 2.0],
            amplitude=[1e20, -1e20, 3.0],
            local_bkg=[0.1, 0.25, 0.125],
        )
    )

    def render():
        return datasets.make_model_image((5, 6), Gaussian2D(), table, **NAMES)

    original = render()
    with r.accelerate_gaussians(photutils=True) as audit:
        a = render()
        table["amplitude"][2] = 1.0
        b = render()
    assert a[2, 1] == 3.125 and b[2, 1] == 1.125
    assert a.tobytes() == original.tobytes() and b.tobytes() == render().tobytes()
    assert audit.images == 2


@pytest.mark.parametrize(
    "kind",
    [
        "nonfinite",
        "zero_sigma",
        "float32",
        "masked",
        "unit",
        "extreme",
        "empty",
        "shape_column",
        "params_map",
        "method",
        "state",
        "subclass",
        "missing",
        "wrong_model",
        "badshape",
        "invalid_arg",
        "unknown_keyword",
        "key",
        "bbox",
        "invalid_table",
        "custom",
        "budget",
    ],
)
def test_fallback_observations_and_failures(kind, monkeypatch):
    table = catalog(4)
    opts = NAMES.copy()
    model = Gaussian2D()
    shape = (16, 32)
    if kind == "nonfinite":
        table["x_mean"][1] = np.nan
    elif kind == "zero_sigma":
        table["x_stddev"][1] = 0.0
    elif kind == "float32":
        table.replace_column("x_mean", Column(np.asarray(table["x_mean"], dtype=np.float32)))
    elif kind == "masked":
        table.replace_column(
            "x_mean", MaskedColumn(table["x_mean"], mask=[False, True, False, False])
        )
    elif kind == "unit":
        table["amplitude"] = np.ones(4) * u.Jy
    elif kind == "extreme":
        table["theta"][0] = 1.0e3
    elif kind == "empty":
        table = table[:0]
    elif kind == "shape_column":
        table["model_shape"] = [(4, 6)] * 4
    elif kind == "params_map":
        opts["params_map"] = dict(x_mean="y_mean")
    elif kind == "method":
        opts["discretize_method"] = "interp"
    elif kind == "state":
        model.bounding_box = ((-4.0, 9.0), (-8.0, 4.0))
    elif kind == "subclass":

        class Custom(Table):
            pass

        table = Custom(table)
    elif kind == "missing":
        del table["x_mean"]
    elif kind == "wrong_model":
        model = Moffat2D()
    elif kind == "badshape":
        shape = (5, -1)
    elif kind == "invalid_arg":
        opts["discretize_method"] = "bogus"
    elif kind == "unknown_keyword":
        opts["typo"] = 0
    elif kind == "key":
        opts["x_name"] = "z"
    elif kind == "bbox":
        model.bounding_box = None
    elif kind == "invalid_table":
        table = None
    elif kind == "custom":
        model.__dict__["copy"] = lambda: (_ for _ in ()).throw(ValueError("copy hook"))
    elif kind == "budget":
        monkeypatch.setattr("rastropy._gaussian._MAX_PIXELS", 0)
        table["x_mean"] = 1.0
        table["y_mean"] = 1.0

    def render():
        return images.make_model_image(shape, model, table, **opts)

    expected = record(render)
    with r.accelerate_gaussians(photutils=True) as audit:
        assert record(render) == expected
    assert audit.images == audit.grids == 0 and audit.fallbacks >= 1 and audit.restored


@pytest.mark.parametrize(
    "initial", [dict(theta=np.inf), dict(x_stddev=1e308), dict(y_stddev=np.inf)]
)
def test_template_warnings_precede_table_overrides(initial):
    model = Gaussian2D(**initial)
    table = catalog(3)

    def render():
        return datasets.make_model_image((24, 25), model, table, **NAMES)

    expected = record(render)
    assert expected[0][0] is np.ndarray and expected[1]
    with r.capture_dispatch() as trace, r.accelerate_gaussians(photutils=True) as audit:
        assert record(render) == expected
    # Reference Photutils also evaluates the Gaussian for its unit check and each overlap.
    assert trace["photutils.datasets.make_model_image", "astropy", "original Photutils"] == 1
    assert audit.images == audit.grids == 0 and audit.fallbacks >= 2 and audit.restored


def test_registry_restore_and_disabled_calls(monkeypatch):
    fn = datasets.make_model_image
    model = Gaussian2D()
    table = catalog(7)

    def render():
        return examples.make_model_image((22, 18), model, table, **NAMES)

    expected = record(render)
    with (
        pytest.raises(ValueError, match="sentinel"),
        r.accelerate_gaussians(photutils=True) as audit,
    ):
        assert datasets.make_model_image is examples.make_model_image is images.make_model_image
        assert images.make_model_image is not fn
        with r.use_backend("astropy"):
            assert record(render) == expected
        assert Context().run(record, render) == expected
        with np.errstate(invalid="ignore"):
            assert record(render) == expected
        with monkeypatch.context() as m:
            m.setattr(np, "__version__", "2.4.6")
            assert record(render) == expected
        raise ValueError("sentinel")
    assert audit.images == 0 and audit.restored
    assert datasets.make_model_image is examples.make_model_image is images.make_model_image is fn
