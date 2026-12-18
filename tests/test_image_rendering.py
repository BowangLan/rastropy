"""Display pixels, masks, invalid arguments and state against the installed reference."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from io import BytesIO

import numpy as np
import pytest

import rastropy as rt

mpl = pytest.importorskip("matplotlib")
from astropy.visualization import (  # noqa: E402
    AsinhStretch,
    ImageNormalize,
    LinearStretch,
    SqrtStretch,
    simple_norm,
)
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.colors import Colormap  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from rastropy import _image_rendering as display  # noqa: E402

pytestmark = pytest.mark.skipif(
    mpl.__version__ != "3.11.2"
    or np.__version__ not in ("2.4.6", "2.5.5")
    or sys.platform != "linux"
    or not display._native.short_stack_fp_supported(),
    reason="pinned Linux plotting stack required",
)


def freeze(a):
    return (
        type(a),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.owndata,
        a.flags.writeable,
        a.tobytes(),
    )


def observe(f, x, *args, **kw):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            y = f(x, *args, **kw)
        except Exception as exc:
            state = (type(exc), str(exc))
        else:
            state = (freeze(y), np.shares_memory(y, x))
            if type(y) is np.ma.MaskedArray:
                state += (
                    freeze(y.mask),
                    y.mask is np.ma.nomask,
                    y.hardmask,
                    y.sharedmask,
                    np.shares_memory(y.mask, getattr(x, "mask", None)),
                    type(y.base),
                    y.base.flags.owndata,
                    y.fill_value,
                    y._fill_value.dtype,
                )
    return state, [(v.category, str(v.message)) for v in log]


def both(f, x, *args, **kw):
    before = freeze(x)
    expected = observe(f, x, *args, **kw)
    with rt.capture_dispatch() as counts, rt.accelerate_image_rendering():
        actual = observe(f, x, *args, **kw)
    assert actual == expected and freeze(x) == before
    return counts


@pytest.mark.parametrize("kind", ["u1", ">i2", "<i2", ">u2", "<u2", ">f4", "<f4", ">f8", "<f8"])
@pytest.mark.parametrize("clip", [False, True])
@pytest.mark.parametrize("scale", ["sqrt", "linear"])
def test_fits_storage(kind, clip, scale):
    assert display._supported()
    values = np.random.default_rng(354).uniform(0, 250, (71, 77)).astype(kind)
    values.flags.writeable = False
    limits = simple_norm(values, scale, percent=91, clip=clip)
    before = vars(limits).copy()
    assert both(limits, values) == {("visualization.ImageNormalize", "rust", scale): 1}
    assert vars(limits) == before


@pytest.mark.parametrize("clip", [True, False])
@pytest.mark.parametrize("mask", ["none", "scalar", "empty", "some", "all"])
def test_blank_pixels_and_signed_zeros(clip, mask):
    values = np.resize(
        np.array([0.0, -0.0, np.nextafter(0.0, -1.0), 1.0, 2.0, 1.01, -3.5, 1e100]), (65, 128)
    )
    if mask != "none":
        if mask == "scalar":
            values = np.ma.array(values)
        else:
            hidden = {
                "some": values > 1.0,
                "all": np.ones(values.shape, bool),
                "empty": np.zeros(values.shape, bool),
            }[mask]
            values = np.ma.array(values, mask=hidden, hard_mask=True)
            values.data[hidden] = np.nan
    f = ImageNormalize(vmin=0.0, vmax=1.0, stretch=SqrtStretch())
    assert both(f, values, clip=clip, invalid=-0.25)
    if mask == "some" and not clip:
        with rt.accelerate_image_rendering():
            y = f(values)
        y.mask[0, 0] = True
        assert values.mask[0, 0]


@pytest.mark.parametrize("name", ["gray", "viridis", "coolwarm"])
@pytest.mark.parametrize("n", [1, 3, 256, 257])
@pytest.mark.parametrize("byte", [True, False])
@pytest.mark.parametrize("masked", [False, True])
def test_colormap_edges(name, n, byte, masked):
    cm = (
        mpl.colormaps[name]
        .resampled(n)
        .with_extremes(under="red", over="green", bad=(0.1, 0.5, 0.7, 0.25))
    )
    edges = np.arange(n + 1) / n
    x = np.resize(
        np.r_[
            np.nextafter(edges, -np.inf),
            edges,
            np.nextafter(edges, np.inf),
            -0.0,
            1.0,
            0.0,
            1e99,
            -1e99,
        ],
        (71, 77),
    )
    if masked:
        x = np.ma.array(x, mask=x == 1.0)
    assert both(cm, x, bytes=byte) == {
        ("matplotlib.Colormap", "rust", "bytes" if byte else "float"): 1
    }
    cm = cm.with_extremes(under="white")
    assert both(cm, x, bytes=byte)


@pytest.mark.parametrize("kind", ["f8", "f4"])
def test_unset_limits_and_fallback(kind):
    x = np.linspace(-1.0, 2.0, 8192, dtype=kind).reshape(128, 64)
    for norm in [ImageNormalize(), ImageNormalize(vmin=0.0, stretch=SqrtStretch())]:
        import copy

        other = copy.deepcopy(norm)
        expect = observe(norm, x)
        with rt.capture_dispatch() as counts, rt.accelerate_image_rendering():
            actual = observe(other, x)
        assert actual == expect and not counts
        assert other.vmin == norm.vmin and other.vmax == norm.vmax
    for a, b in [(1.0, 1.0), (10.0, 0.0), (-1e308, 1e308)]:
        assert not both(ImageNormalize(vmin=a, vmax=b), x)
    for st in [AsinhStretch(), LinearStretch(0.9, 0.1)]:
        assert not both(ImageNormalize(vmin=0.0, vmax=1.0, stretch=st), x)
    f = ImageNormalize(vmin=0.0, vmax=1.0, stretch=SqrtStretch(), invalid=None)
    assert not both(f, x)
    norm = ImageNormalize(vmin=0.0, vmax=1.0, stretch=SqrtStretch())
    cm = mpl.colormaps["gray"]
    for a in [x.T, x[:2], x[::-1], np.ma.array(x, mask=x < 0.0).astype("i2")]:
        assert not both(norm, a)
        assert not both(cm, a)
    for special in [np.nan, np.inf, -np.inf]:
        x[0, 0] = special
        assert not both(norm, x)
        assert not both(cm, x)
    x[0, 0] = 0
    assert not both(cm, x, alpha=np.ones(9))
    assert not both(norm, x, unknown=1)
    assert not both(norm, x, None, clip=False)
    with np.errstate(all="raise"):
        assert not both(norm, x)
        assert not both(cm, x)


def test_routing_and_restoration(monkeypatch):
    f = ImageNormalize(vmin=0.0, vmax=5.0)
    x = np.ones((100, 100))
    cm = mpl.colormaps["viridis"]
    methods = ImageNormalize.__call__, Colormap.__call__

    def call():
        with rt.capture_dispatch() as counts:
            cm(f(x))
        return counts

    with pytest.raises(RuntimeError, match="restore"):
        with rt.accelerate_image_rendering():
            with rt.accelerate_image_rendering():
                assert len(call()) == 2
            with rt.use_backend("astropy"):
                assert not call()
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert not pool.submit(copy_context().run, call).result()
            with monkeypatch.context() as patch:
                patch.setattr(np, "clip", lambda *a: None)
                assert not call()
            raise RuntimeError("restore")
    assert (ImageNormalize.__call__, Colormap.__call__) == methods

    def replace(self, x):
        return x

    try:
        with rt.accelerate_image_rendering():
            ImageNormalize.__call__ = replace
            assert f(x) is x
        assert ImageNormalize.__call__ is replace
    finally:
        ImageNormalize.__call__ = methods[0]


def test_empty_and_nonfinite_storage():
    with pytest.raises(ValueError, match="display plane"):
        display._SCALE(np.zeros((12, 7), "u1"), "f8", True, [1.0, 2.0, 3.0], False, False)
    for shape in ((0, 4), (4, 3), (3, 4), (65540, 4), (7, 32)):
        with pytest.raises(ValueError):
            display._PAINT(np.ones((2, 2)), np.zeros(shape, "u1"), True)
    x = np.ones((128, 128))
    x.view("u8")[9, 8] = 0x7FF0000000000001
    assert not both(ImageNormalize(vmin=-1.0, vmax=3.0), x)
    assert not both(mpl.colormaps["gray"], x)


@pytest.mark.parametrize("dpi", [80, 200])
def test_encoded_figure(dpi):
    def draw():
        x = np.arange(30000.0).reshape(150, 200)
        x[3::9, :14] = np.nan
        fig = Figure(figsize=(4, 3), dpi=dpi)
        canvas = FigureCanvasAgg(fig)
        ax = fig.subplots()
        im = ax.imshow(x, norm=simple_norm(x, "sqrt", percent=97.0), origin="lower")
        stream = BytesIO()
        canvas.print_png(stream)
        return (
            stream.getvalue(),
            bytes(canvas.buffer_rgba()),
            im.stale,
            fig.stale,
            ax.get_xlim(),
            ax.get_ylim(),
            im.get_clim(),
        )

    expected = draw()
    with rt.capture_dispatch() as counts, rt.accelerate_image_rendering():
        assert draw() == expected
    assert counts


def _colorizer(n=256, lo=0.0, hi=1.0, name="viridis"):
    from matplotlib.colorizer import Colorizer
    from matplotlib.colors import Normalize

    palette = (
        mpl.colormaps[name]
        .resampled(n)
        .with_extremes(under="red", over="green", bad=(0.1, 0.5, 0.7, 0.25))
    )
    palette.get_bad()
    return Colorizer(cmap=palette, norm=Normalize(lo, hi))


def _compare_colors(c, x, **kw):
    expected = observe(c.to_rgba, x, **kw)
    with rt.capture_dispatch() as calls, rt.accelerate_image_rendering(fused=True):
        assert observe(c.to_rgba, x, **kw) == expected
    return calls


@pytest.mark.parametrize("n", [1, 3, 255, 256, 257, 65536])
@pytest.mark.parametrize("lo,hi", [(-13.5, 17.75), (600.0, 800.0), (0.0, 1.0), (-1e-101, 1e-100)])
@pytest.mark.parametrize("byte", [True, False])
@pytest.mark.parametrize("name", ["viridis", "coolwarm"])
def test_fused_colors(n, lo, hi, byte, name):
    c = _colorizer(n, lo, hi, name)
    edges = lo + np.arange(n + 1) / n * (hi - lo)
    x = np.concatenate(
        [
            np.nextafter(edges, -np.inf),
            edges,
            np.nextafter(edges, np.inf),
            [-1e150, 1e150, -0.0, 0.0, np.finfo(float).tiny],
        ]
    )
    x = np.resize(x, (max(64, (len(x) + 63) // 64), 64))
    if name == "viridis":
        x = np.ma.asarray(x)
    x.flags.writeable = False
    raw = x.tobytes()
    assert _compare_colors(c, x, bytes=byte) == {
        ("matplotlib.Colorizer.to_rgba", "rust", "bytes" if byte else "float"): 1
    }
    assert x.tobytes() == raw and not x.flags.writeable


def test_fused_invalid_native_bounds():
    x = np.zeros((64, 64))
    lut = np.zeros((4, 32), np.uint8)
    for low, span in ((np.nan, 1), (1, np.inf), (0, -1), (0, 0), (0, 1e-101), (1e101, 1)):
        assert display._PAINT(x, lut, False, [low, span]) is None


def test_colorizer_transition_and_reuse():
    from matplotlib.colorizer import Colorizer

    x = np.linspace(-3, 27, 4096).reshape(64, 64)

    def run():
        events = []
        c = Colorizer(cmap="viridis")
        c.callbacks.connect("changed", lambda: events.append((c.norm.vmin, c.norm.vmax)))
        record = []
        for i in range(5):
            if i == 2:
                c.set_clim(1, 4)
                c.cmap = c.cmap.with_extremes(under="red")
            if i == 3:
                c.norm.clip = True
            if i == 4:
                c.norm.clip = False
                c.cmap = "inferno"
            record.append((observe(c.to_rgba, x), tuple(events), c.cmap._isinit))
        return record

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", mpl.MatplotlibDeprecationWarning)
        expected = run()
        with rt.capture_dispatch() as calls, rt.accelerate_image_rendering(fused=True):
            assert run() == expected
    assert calls[("matplotlib.Colorizer.to_rgba", "rust", "float")] == 2


def test_colorizer_fallbacks_and_failures():
    c = _colorizer()
    x = np.linspace(0, 1, 64 * 64).reshape(64, 64)
    for a in (
        x.T,
        x[:63],
        x[:, ::-1],
        x.astype("f4"),
        x.astype(">f8"),
        np.ma.array(x, mask=(x > 0.5)),
        np.ma.array(x, mask=False),
        np.ones((64, 64, 4)),
        np.zeros((64, 64, 2)),
        np.ones((64, 64), dtype="i2"),
        x.view(np.dtype(float, metadata={"key": "tag"})),
    ):
        assert not any("to_rgba" in k[0] for k in _compare_colors(c, a))
    for kw in [dict(alpha=0.5), dict(alpha=[1, 2]), dict(norm=False), dict(unknown=None)]:
        assert not any("to_rgba" in k[0] for k in _compare_colors(c, x, **kw))
    for a, b in [(2.0, 1.0), (0.0, 0.0), (-1e150, 1e150), (0.0, 1e-101)]:
        assert not any("to_rgba" in k[0] for k in _compare_colors(_colorizer(3, a, b), x))
    for special in (np.inf, -np.inf, np.nan, np.nextafter(1e150, np.inf)):
        x[0, 0] = special
        assert not any("to_rgba" in k[0] for k in _compare_colors(c, x))
    x.view("u8")[0, 0] = 0x7FF0000000000001
    assert not any("to_rgba" in k[0] for k in _compare_colors(c, x))


def test_colorizer_context_and_binding_guards(monkeypatch):
    from matplotlib.colorizer import Colorizer

    c = _colorizer()
    x = np.zeros((64, 64))
    original = Colorizer.to_rgba

    def call():
        with rt.capture_dispatch() as log:
            c.to_rgba(x)
        return log

    with rt.accelerate_image_rendering():
        assert Colorizer.to_rgba is original
        assert call() == {("matplotlib.Colormap", "rust", "float"): 1}
    with pytest.raises(RuntimeError, match="exit"):
        with rt.accelerate_image_rendering(fused=True):
            with rt.accelerate_image_rendering(fused=True):
                assert call() == {("matplotlib.Colorizer.to_rgba", "rust", "float"): 1}
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(copy_context().run, call).result()
            with np.errstate(under="raise"):
                assert not call()
            with monkeypatch.context() as patch:
                patch.setattr(
                    mpl.colors.Normalize,
                    "process_value",
                    staticmethod(lambda x: (np.ma.asarray(x), True)),
                )
                with pytest.raises(TypeError):
                    call()
            raise RuntimeError("exit")
    assert Colorizer.to_rgba is original
    try:
        with rt.accelerate_image_rendering(fused=True):
            Colorizer.to_rgba = lambda self, x: 42
        assert c.to_rgba(x) == 42
    finally:
        Colorizer.to_rgba = original


def test_fused_reciprocal_rounding():
    # A compiler or implementation using x * (1 / span) would choose the wrong bin.
    a = np.arange(1, 256, dtype=np.float64) * 49 / 256
    sample = a[(a / 49 * 256).astype(int) != (a * (1 / 49) * 256).astype(int)]
    assert sample.size
    assert _compare_colors(_colorizer(256, 0.0, 49.0), np.resize(sample, (64, 64))) == {
        ("matplotlib.Colorizer.to_rgba", "rust", "float"): 1
    }
