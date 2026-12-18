"""Differential checks of vertex counts, WCSAxes plots and Matplotlib state."""

import hashlib
import io
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import numpy as np
import pytest

import rastropy as rt

mpl = pytest.importorskip("matplotlib")
from astropy import units as u  # noqa: E402
from astropy.coordinates import SkyCoord  # noqa: E402
from astropy.wcs import WCS  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.legend import Legend  # noqa: E402
from matplotlib.transforms import Affine2D, Bbox, BboxBase, TransformedBbox  # noqa: E402

from rastropy import _plot_legends as pl  # noqa: E402

pytestmark = pytest.mark.skipif(
    mpl.__version__ != "3.11.2"
    or np.__version__ not in ("2.4.6", "2.5.5")
    or sys.implementation.name != "cpython",
    reason="requires the locked plotting stack",
)
NATIVE = ("Bbox.count_contains", "rust", "open rectangle")
PACKED = ("Legend._auto_legend_data", "numpy", "packed offsets")


def test_locked_bindings_are_supported():
    assert pl._supported()


def snapshot(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            result = fn(*args, **kwargs)
            value = type(result), result
        except Exception as exc:
            value = type(exc), str(exc)
    return value, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("n", [0, 1, 255, 256, 257, 4097, 65536, 65537])
@pytest.mark.parametrize(
    "bounds", [(1, 0, -1, 2), (-1, 1, 1, 1), (-np.inf, -np.inf, np.inf, np.inf), (np.nan, 0, 1, 2)]
)
def test_open_count_and_precision(n, bounds):
    p = np.random.default_rng(689).normal(size=(n, 2))
    edges = [
        -np.inf,
        -1.0,
        np.nextafter(-1.0, 0),
        -0.0,
        0.0,
        np.nextafter(0.0, 1.0),
        1.0,
        np.nextafter(1.0, 0.0),
        2.0,
        np.inf,
        np.nan,
    ]
    grid = np.array([(x, y) for x in edges for y in edges])
    p[: len(grid)] = grid[:n]
    p.flags.writeable = False
    saved = p.tobytes()
    with np.errstate(all="raise"):
        expected = snapshot(Bbox.from_extents(*bounds).count_contains, p)
        box = Bbox.from_extents(*bounds)
        with rt.capture_dispatch() as calls, rt.accelerate_plot_legends():
            assert snapshot(box.count_contains, p) == expected
            assert np.geterr()["invalid"] == "raise"
    assert p.tobytes() == saved
    assert calls[NATIVE] == int(n >= 256)


@pytest.mark.parametrize(
    "kind",
    [
        "list",
        "masked",
        "strided",
        "f32",
        "unaligned",
        "broadcast",
        "unit",
        "box",
        "empty",
        "badshape",
        "argument",
        "missing",
    ],
)
def test_fallback_and_errors(kind):
    p = np.arange(1600, dtype=float).reshape(800, 2)
    box = Bbox.from_bounds(10.0, 15.0, 78.0, 82.0)
    if kind == "list":
        p = list(p)
    if kind == "masked":
        p = np.ma.array(p, mask=True)
    if kind == "strided":
        p = p[::2]
    if kind == "f32":
        p = p.astype("f4")
    if kind == "unaligned":
        q = np.ndarray(p.shape, buffer=bytearray(p.nbytes + 1), offset=1, dtype=float)
        q[:] = p
        p = q
    if kind == "broadcast":
        p = np.broadcast_to(p[0], p.shape)
    if kind == "unit":
        p = p * u.m
    if kind == "box":
        box = TransformedBbox(box, Affine2D().translate(1, 1))
    if kind == "empty":
        p = p[:0]
    if kind == "badshape":
        p = p.reshape(-1, 4)
    args = () if kind in ("argument", "missing") else (p,)
    kwargs = {"points": p} if kind == "argument" else {}
    expected = snapshot(box.count_contains, *args, **kwargs)
    with rt.capture_dispatch() as calls, rt.accelerate_plot_legends():
        assert snapshot(box.count_contains, *args, **kwargs) == expected
    assert not calls


def render(kind):
    fig = Figure(figsize=(4, 3), dpi=88)
    canvas = FigureCanvasAgg(fig)
    w = WCS(naxis=2)
    w.wcs.crval = [275.2, -16.2]
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.cdelt = [-0.01, 0.01]
    w.wcs.crpix = [256.0, 256.0]
    ax = fig.add_subplot(projection=w if kind == "wcs" else None)
    p = np.random.default_rng(15).normal(size=(4097, 2))
    x, y = p.T
    y[11:37] = np.nan
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        if kind == "wcs":
            c = SkyCoord((275.2 + x) * u.deg, (-16.2 + y) * u.deg)
            ax.scatter_coord(c, s=1, label="stars")
        else:
            ax.scatter(x, np.ma.masked_invalid(y), s=1, label="flux")
            if kind == "several":
                ax.scatter(x + 2, y, s=1, label="second")
            if kind == "patch":
                ax.axvspan(-1, 1)
            if kind == "log":
                ax.set_xscale("log")
            ax.plot(x[:1025], y[:1025], label="model", lw=0.2)
        legend = ax.legend(loc="best")
        renderer = canvas.get_renderer()
        _, _, rows = legend._auto_legend_data(renderer)
        assert type(rows) is list
        observations = []
        for dx in (0.0, 1.0):
            if dx:
                a = ax.collections[0]
                a.set_offsets(a.get_offsets() + [dx, 0])
                ax.set_ylim(-0.5, 2)
            target = io.BytesIO()
            canvas.print_png(target)
            observations.append(
                (
                    hashlib.sha256(target.getvalue()).hexdigest(),
                    legend.get_window_extent(renderer).bounds,
                    tuple(c.get_offsets().data.tobytes() for c in ax.collections),
                    tuple(ax.dataLim.bounds),
                    legend._loc,
                    legend.stale,
                    fig.stale,
                )
            )
    return observations, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("kind", ["wcs", "scatter", "several", "patch", "log"])
def test_figure_after_replacing_offsets(kind):
    expected = render(kind)
    with rt.capture_dispatch() as calls, rt.accelerate_plot_legends():
        actual = render(kind)
    assert expected == actual
    assert calls[NATIVE] > 0
    assert bool(calls[PACKED]) == (kind != "patch")


def test_restore_and_context():
    original = Legend._auto_legend_data, BboxBase.count_contains
    p = np.ones((258, 2))
    box = Bbox.from_bounds(0, 0, 2, 2)

    def work():
        with rt.capture_dispatch() as calls:
            assert box.count_contains(p) == len(p)
        return calls[NATIVE]

    with pytest.raises(RuntimeError, match="exit"):
        with rt.accelerate_plot_legends():
            with rt.use_backend("astropy"):
                assert work() == 0
            with rt.accelerate_plot_legends():
                assert work() == 1
            old = copy_context()
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(copy_context().run, work).result() == 0
            raise RuntimeError("exit")
    assert old.run(work) == 0
    assert original == (Legend._auto_legend_data, BboxBase.count_contains)


def test_keep_replacement(monkeypatch):
    original = BboxBase.count_contains

    def replacement(*a):
        return -1

    monkeypatch.setattr(BboxBase, "count_contains", original)
    with rt.accelerate_plot_legends():
        BboxBase.count_contains = replacement
    assert BboxBase.count_contains is replacement
