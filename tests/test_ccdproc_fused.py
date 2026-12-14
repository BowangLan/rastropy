"""Whole-list CCDProc parity with the optional locked consumer."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import Context

import numpy as np
import pytest
from astropy import log
from astropy.io import fits
from astropy.nddata import CCDData, StdDevUncertainty
from astropy.wcs import WCS

import rastropy as r

cp = pytest.importorskip("ccdproc")
from test_ccdproc_exposure import frames, image, invoke, state  # noqa: E402

pytestmark = pytest.mark.skipif(
    cp.__version__ != "2.5.1" or cp.combiner.HAS_BOTTLENECK,
    reason="requires the CCDProc NumPy profile",
)


@pytest.mark.parametrize("mode", ["average", "sum", "median"])
@pytest.mark.parametrize("dtype", ["u1", "u2", "i2", "u4", "i4", "f4", "f8"])
@pytest.mark.parametrize("pair", [None, "default", "mean", "median", "mad_std", "nan", "array"])
def test_list_route(mode, dtype, pair):
    rng = np.random.default_rng(244)
    a = rng.integers(20, 36, size=(6, 37, 48)).astype(dtype)
    if a.dtype.kind == "f":
        a += rng.normal(0, 0.5, a.shape).astype(dtype)
        a[:, 0, 0] = -0.0
    a[0] = a[1]  # duplicate values exercise the zero-MAD branch
    a[-1, 3, 4] = 219
    mask = np.zeros(a.shape, "u1")
    mask[4:, ::5, ::4] = 255
    mask[5, 3, 4] = 1
    a.flags.writeable = mask.flags.writeable = False
    source = [
        CCDData(
            x[:, :43],
            mask=m[:, :43].view(bool),
            unit="adu",
            meta=fits.Header({"GAIN": 1.25, "OBSERVER": "J. Doe", "NCOMBINE": 17}),
        )
        for x, m in zip(a, mask, strict=True)
    ]
    kw = dict(
        method=mode,
        sigma_clip=pair is not None,
        sigma_clip_low_thresh=2.0,
        sigma_clip_high_thresh=2.25,
    )
    if pair in ("mad_std", "median", "mean", "array", "nan"):
        c, s = {
            "array": (np.mean, np.std),
            "nan": (np.nanmean, np.nanstd),
            "mean": ("mean", "std"),
            "median": ("median", "std"),
            "mad_std": ("median", "mad_std"),
        }[pair]
        kw.update(sigma_clip_func=c, sigma_clip_dev_func=s)
    before = [image(f) for f in source]
    expected = cp.combine(source, **kw)
    with r.accelerate_ccdproc() as run, r.capture_dispatch() as calls:
        actual = cp.combiner.combine(img_list=source, **kw)
    assert image(actual) == image(expected)
    assert run.restored and run.fused == run.combinations == 1
    assert run.stacks == int(pair is not None)
    assert calls == {("ccdproc.combine", "rust", mode): 1}
    actual.mask[:] = True
    actual.data[:] = 0
    actual.uncertainty.array[:] = -1.0
    actual.meta["GAIN"] = 22
    assert before == [image(f) for f in source]


@pytest.mark.parametrize("n", [3, 4, 5, 6, 7, 8, 13, 16, 32, 64])
@pytest.mark.parametrize("mask", ["some", "nan", "none", "noncanonical"])
def test_combiner_median(n, mask):
    src = frames(n, mask)
    obj = cp.Combiner(src)
    before = state(obj)
    expected = obj.median_combine()
    with r.accelerate_ccdproc() as run:
        out = obj.median_combine()
        assert image(out) == image(expected)
        assert state(obj) == before
        obj.data_arr[0, 1, 1] = -109.0
        updated = obj.median_combine()
    assert image(updated) == image(obj.median_combine())
    assert run.combinations == 2 and not run.fused


@pytest.mark.parametrize(
    "reason",
    [
        "empty",
        "unequal",
        "units",
        "axis",
        "ndarray",
        "tuple",
        "limit",
        "method",
        "dtype",
        "uncertainty",
        "sigma",
        "all",
        "nan",
        "infinity",
        "weights",
        "scale",
        "wcs",
        "metadata",
        "disable",
        "callback",
        "shape",
        "tiny",
        "clip",
        "output",
        "swapped",
        "too_many",
        "badbind",
        "unknown",
        "custom",
    ],
)
@pytest.mark.parametrize("promote", [False, True])
def test_stock_fallback(tmp_path, reason, promote, monkeypatch):
    src = frames(6, "all" if reason == "all" else "none")
    kw = {"method": "median"}
    if reason == "empty":
        src = []
    elif reason == "unequal":
        src[2] = src[2][:-1]
    elif reason == "units":
        src[-1].unit = "adu"
    elif reason == "axis":
        src = [f[0] for f in src]
    elif reason == "ndarray":
        src[0].data = np.asfortranarray(src[0].data)
    elif reason == "tuple":
        src = tuple(src)
    elif reason == "limit":
        kw["mem_limit"] = 0.0
    elif reason == "method":
        kw["method"] = "invalid"
    elif reason == "dtype":
        kw["dtype"] = np.float32
    elif reason == "uncertainty":
        src[0].uncertainty = StdDevUncertainty(np.ones(src[0].shape, "f4"))
    elif reason == "sigma":
        kw.update(sigma_clip=True, sigma_clip_low_thresh=-1)
    elif reason in ("nan", "infinity"):
        src[-1].data[-1, -1] = np.nan if reason == "nan" else np.inf
        kw["sigma_clip"] = True
    elif reason == "weights":
        kw["weights"] = np.arange(1, 7)
    elif reason == "scale":
        kw["scale"] = np.ones(6)
    elif reason == "wcs":
        src[0].wcs = WCS(naxis=2)
    elif reason == "metadata":
        src[0].meta["list"] = ["test"]
    elif reason == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    elif reason == "callback":
        kw["combine_uncertainty_function"] = np.nanstd
    elif reason == "shape":
        src = [f[:1] for f in src]
    elif reason == "tiny":
        src[-1].data[0, 0] = 1e-189
    elif reason == "clip":
        kw["minmax_clip"] = True
    elif reason == "output":
        kw.update(output_file=tmp_path / "out.fits", overwrite_output=True)
    elif reason == "swapped":
        src[1].data = src[1].data.astype(">f8")
    elif reason == "too_many":
        src = [src[0]] * 65
    elif reason == "badbind":
        kw["img_list"] = src
    elif reason == "unknown":
        kw["surprise"] = 7
    elif reason == "custom":
        kw.update(sigma_clip=True, sigma_clip_func=np.nanmedian)

    def call():
        return cp.combine(src, **kw)

    stock = invoke(call, promote)
    with r.accelerate_ccdproc() as run:
        assert invoke(call, promote) == stock
        assert run.fused == 0


def test_preexisting_mask_does_not_remove_sample_from_bounds():
    # Excluding the fourth sample before clipping would also reject the third.
    src = [
        CCDData(np.full((35, 35), x, dtype="i2"), unit="adu", mask=np.full((35, 35), x == 100))
        for x in [0, 1, 10, 100]
    ]
    kw = dict(sigma_clip=True, sigma_clip_low_thresh=1.0, sigma_clip_high_thresh=1.0)
    expected = cp.combine(src, **kw)
    with r.accelerate_ccdproc() as run:
        actual = cp.combine(src, **kw)
    assert run.fused == 1 and (actual.data == 11 / 3).all()
    assert image(actual) == image(expected)


def test_logging_context_and_aliases():
    source = frames(6, "none", (111, 108))
    old = cp.combine
    opts = dict(mem_limit=1_000_000, method="median")
    with log.log_to_list() as baseline:
        expected = image(old(source, **opts))
    with r.accelerate_ccdproc() as run:
        wrapped = cp.combine
        assert wrapped is cp.combiner.combine and wrapped is not old
        with log.log_to_list() as seen:
            assert image(wrapped(source, **opts)) == expected
        assert image(old(source, **opts)) == expected
        with ThreadPoolExecutor(1) as pool:
            assert image(pool.submit(wrapped, source, **opts).result()) == expected
        assert image(Context().run(wrapped, source, **opts)) == expected
        with r.use_backend("astropy"):
            assert image(wrapped(source, **opts)) == expected
    assert cp.combine is old is cp.combiner.combine
    assert image(wrapped(source, **opts)) == expected
    assert run.restored and run.fused == 1
    assert len(seen) == len(baseline) == 1
    assert [(a.msg, a.origin, a.levelno) for a in seen] == [
        (a.msg, a.origin, a.levelno) for a in baseline
    ]


def test_replaced_binding_left_intact():
    old = cp.combine

    def replacement():
        return 51

    try:
        with pytest.raises(RuntimeError, match="replacement"), r.accelerate_ccdproc() as run:
            cp.combine = replacement
            cp.combiner.combine(frames(6, "none"))
        assert cp.combine is replacement and cp.combiner.combine is old
        assert not run.fused
    finally:
        cp.combine = old
