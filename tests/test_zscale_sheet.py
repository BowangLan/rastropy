"""FITS to display limits to encoded pixels, including orientation and padding."""

from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from astropy.visualization import ZScaleInterval

import rastropy as rt
from examples import zscale_sheet as demo
from rastropy import _image_limits, _native


def write_frame(path, data, ext=0):
    if ext:
        fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(data=data)]).writeto(path)
    else:
        fits.writeto(path, data)
    return path


def test_empty_and_mismatched_frames(tmp_path):
    with pytest.raises(ValueError, match="at least one"):
        demo.cube([])
    a = write_frame(tmp_path / "0.fits", np.ones((12, 17), "i2"))
    for i, arr in enumerate((np.ones((13, 17), "i2"), np.ones((12, 17), "f4"))):
        b = write_frame(tmp_path / f"b{i}.fits", arr)
        with pytest.raises(ValueError, match="dimensions and dtype"):
            demo.cube([a, b])
    spectrum = write_frame(tmp_path / "spec.fits", np.zeros(65536))
    with pytest.raises(ValueError, match="2D"):
        demo.cube([spectrum])


def test_tile_origin_clipping_and_rounding():
    a = np.array([[0, 1, -1], [np.inf, np.nan, -np.inf], [3, 4, 5]])
    expected = np.array([[191, 255, 255], [255, 0, 0], [0, 64, 0]], dtype="u1")
    np.testing.assert_array_equal(demo.tile(a, (0, 4), 1), expected, strict=True)
    np.testing.assert_array_equal(demo.tile(a, (0, 4), 2), expected[::2, ::2], strict=True)
    assert not demo.tile(a, (7, 7), 1).any()


def encode(cuts):
    return [[(type(v), np.asarray(v).tobytes()) for v in pair] for pair in cuts]


@pytest.mark.parametrize("per_frame", [True, False])
@pytest.mark.parametrize(("dtype", "ext"), [("i2", 0), ("u2", 0), ("f4", 1)])
def test_sheet_complete_output_and_limits(tmp_path, dtype, ext, per_frame):
    image = pytest.importorskip("PIL.Image")
    raw = np.random.default_rng(375).integers(100, 1024, (6, 257, 259))
    frames = (raw + np.arange(6)[:, None, None] * 1000).astype(dtype)
    if dtype == "f4":
        frames[::2, 3::9, 0::15] = np.nan
    paths = [write_frame(tmp_path / f"img{i}.fits", a, ext) for i, a in enumerate(frames)]
    before = [p.read_bytes() for p in paths]
    data = demo.cube(iter(paths), ext)
    assert data.flags.c_contiguous and not np.shares_memory(data, frames)
    np.testing.assert_array_equal(data, frames)
    z = ZScaleInterval(contrast=0.2)
    ref = [z.get_limits(a) for a in data] if per_frame else [z.get_limits(data)] * 6
    expected = np.zeros((2 * 33, 4 * 33), dtype="u1")
    for i, (a, (lo, hi)) in enumerate(zip(frames, ref, strict=True)):
        row, col = divmod(i, 4)
        raw = a[::8, ::8][::-1].astype(float)
        scaled = (raw - float(lo)) / (float(hi) - float(lo))
        region = expected[row * 33 : (row + 1) * 33, col * 33 : (col + 1) * 33]
        region[:] = np.round(np.nan_to_num(scaled).clip(0, 1) * 255)
    kw = {"contrast": 0.2, "ext": ext, "per_frame": per_frame}
    stock = tmp_path / "plain.png"
    target = tmp_path / "fast.png"
    assert encode(demo.sheet(paths, stock, **kw)) == encode(ref)
    original = ZScaleInterval.get_limits
    with rt.capture_dispatch() as calls, rt.accelerate_fits(), rt.accelerate_image_limits():
        got = demo.sheet(paths, target, **kw)
    assert ZScaleInterval.get_limits is original
    assert encode(got) == encode(ref)
    if _image_limits._standard() and _native.short_stack_fp_supported():
        assert calls["visualization.ZScaleInterval.get_limits", "rust", "sample"] == (
            6 if per_frame else 1
        )
    assert target.read_bytes() == stock.read_bytes()
    with image.open(target) as png:
        assert (png.mode, png.format) == ("L", "PNG")
        np.testing.assert_array_equal(np.asarray(png), expected, strict=True)
    assert [p.read_bytes() for p in paths] == before


def test_main_and_failures(tmp_path, capsys, monkeypatch):
    pytest.importorskip("PIL.Image")
    data = np.arange(1024).astype("i2").reshape(32, 32)
    source = write_frame(tmp_path / "single.fits", data)
    out = tmp_path / "output.png"
    for step in (0, -1, 1.0, True):
        with pytest.raises(ValueError, match="positive integer"):
            demo.sheet([source], out, step=step)
    assert not out.exists()
    monkeypatch.setattr("sys.argv", ["zscale_sheet", str(out), str(source), "--per-frame"])
    demo.main()
    path, low, high = capsys.readouterr().out.strip().rsplit(" ", 2)
    assert Path(path) == source
    assert (float(low), float(high)) == ZScaleInterval().get_limits(data)
    original = out.read_bytes()
    with pytest.raises(FileExistsError):
        demo.sheet([source], out)
    assert out.read_bytes() == original


def test_rendering_fallback_with_different_matplotlib_bindings(monkeypatch):
    mpl = pytest.importorskip("matplotlib")
    from astropy.visualization import ImageNormalize
    from matplotlib.colors import Colormap

    from rastropy import _image_rendering as display

    original = (ImageNormalize.__call__, Colormap.__call__)
    if mpl.__version__ == "3.11.2":
        # A missing private binding on an otherwise qualified installation.
        monkeypatch.setattr(
            display, "_BINDINGS", (*display._BINDINGS, (Colormap, "_unavailable", None))
        )
    for fused in (True, False):
        with rt.accelerate_image_rendering(fused=fused):
            assert not display._supported()
            assert (ImageNormalize.__call__, Colormap.__call__) == original
            assert ZScaleInterval().get_limits(np.arange(128)) == (0, 127)
        assert (ImageNormalize.__call__, Colormap.__call__) == original
