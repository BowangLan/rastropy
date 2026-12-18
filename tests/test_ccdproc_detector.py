"""Exercise the whole L.A.Cosmic adapter against the unmodified detector."""

import contextlib
import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty

import rastropy as rt
from rastropy import _native

cp = pytest.importorskip("ccdproc")
ac = pytest.importorskip("astroscrappy")
original = ac.detect_cosmics
clean = cp.cosmicray_lacosmic
pytestmark = pytest.mark.skipif(
    (cp.__version__, ac.__version__, np.__version__) != ("2.5.1", "1.3.0", "2.5.5"),
    reason="requires the locked CCDProc consumer",
)


def state(a):
    if type(a) is tuple:
        return tuple(map(state, a))
    if type(a) is CCDData:
        s = a.uncertainty
        return (
            type(a),
            a.unit,
            list(a.meta.items()),
            state(a.data),
            state(a.mask),
            None if s is None else (type(s), s.unit, state(s.array), s.parent_nddata is a),
        )
    if a is None:
        return None
    return type(a), a.shape, a.dtype.str, a.strides, a.flags.num, a.tobytes()


def observe(func, *args, **kw):
    output = io.StringIO()
    with warnings.catch_warnings(record=True) as log, contextlib.redirect_stdout(output):
        warnings.simplefilter("always")
        try:
            value = state(func(*args, **kw))
        except Exception as exc:
            value = (type(exc), str(exc), type(exc.__cause__), str(exc.__cause__))
    return value, [(w.category, str(w.message)) for w in log], output.getvalue()


def scene(h=39, w=53):
    x = np.random.default_rng(189).normal(50, 15, (h, w))
    x[5:8, 9:12] = 77000
    x[h // 2, w // 2] = 22019
    return x


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize(
    "shape",
    [
        (9, 31),
        (31, 9),
        (16, 16),
        (33, 41),
        (96, 256),
        (97, 257),
        (105, 265),
        (194, 513),
        (318, 790),
    ],
)
def test_tile_halos_corners_and_masked_means(shape, dtype):
    h, w = shape
    x = scene(h, w).astype(dtype)
    mask = np.zeros(shape, "?")
    for y in (0, 1, 2, 89, 95, 96, 98, h - 1):
        if y < h:
            for j in (0, 2, 249, 255, 256, 262, w - 2):
                if j < w:
                    x[y, j] = 7503.53125
    mask[h // 2, w // 3] = True
    x.flags.writeable = mask.flags.writeable = False
    before = (state(x), state(mask))
    opt = dict(inmask=mask, gain=1.12345678, readnoise=3.345, sigclip=3.03, satlevel=61000.25)
    results = []
    for n in (1, 2, 4):
        truth = original(x, niter=n, **opt)
        with rt.accelerate_ccdproc(fused_lacosmic=True) as s, rt.capture_dispatch() as events:
            m, z = ac.detect_cosmics(x, niter=n, **opt)
        assert s.detectors == 1 and 1 <= s.detector_iterations <= n and s.separable_medians == 0
        assert events["astroscrappy.detect_cosmics", "rust", "tiled detector"] == 1
        assert s.restored and ac.detect_cosmics is original
        assert state((m, z)) == state(truth)
        assert not np.shares_memory(m, mask) and not np.shares_memory(z, x)
        results.append(m)
    assert before == (state(x), state(mask))
    assert all(np.all(a <= b) for a, b in zip(results, results[1:]))


@pytest.mark.parametrize("case", range(40))
def test_random_parameters(case):
    rng = np.random.default_rng(case)
    x = rng.normal(5, 50, (72, 63)).astype("f4" if case % 2 else "f8")
    x[rng.random(x.shape) < 0.05] += rng.uniform(800, 65500)
    options = dict(
        sigclip=rng.uniform(0.01, 8),
        sigfrac=rng.uniform(0.01, 1.2),
        objlim=rng.uniform(0.1, 8),
        gain=rng.uniform(0.15, 4),
        readnoise=rng.uniform(0, 20),
        niter=case % 6 + 1,
        satlevel=rng.uniform(10000, 65000),
    )
    if case % 3:
        options["inmask"] = (rng.random(x.shape) < 0.05).astype(bool if case % 3 == 1 else "u1")
    truth = original(x, **options)
    with rt.accelerate_ccdproc(fused_lacosmic=True) as s:
        result = ac.detect_cosmics(x, **options)
    assert s.detectors == 1 and state(result) == state(truth)


def test_no_candidates_and_edits_during_scope():
    x = np.full((97, 257), 500.0, dtype="f4")
    with rt.accelerate_ccdproc(fused_lacosmic=True) as scope:
        m, z = ac.detect_cosmics(x, niter=16)
        assert not m.any() and state(x) == state(z) and scope.detector_iterations == 1
        x[90, 250] = 9876.0
        m2, z2 = ac.detect_cosmics(x, niter=3)
    assert state((m2, z2)) == state(original(x, niter=3)) and m2.any()
    assert scope.detectors == 2 and scope.detector_iterations == 3 and not m.any()


@pytest.mark.parametrize("as_ccd", [False, True])
def test_public_ccdproc_alias(as_ccd):
    a = scene()
    if as_ccd:
        a = CCDData(
            a,
            unit=u.adu,
            mask=a < 0,
            meta={"OBJECT": "star"},
            uncertainty=StdDevUncertainty(np.sqrt(np.abs(a))),
        )
    before = state(a)
    options = dict(gain=1.1, readnoise=5.0, sigclip=5, gain_apply=False)
    truth = observe(clean, a, **options)
    with rt.accelerate_ccdproc(fused_lacosmic=True) as scope:
        assert clean is cp.cosmicray_lacosmic
        assert observe(clean, a, **options) == truth
    assert state(a) == before and scope.detectors == 1


@pytest.mark.parametrize(
    "options",
    [
        {"verbose": True},
        {"niter": 0},
        {"niter": None},
        {"niter": 1 << 44},
        {"sepmed": False},
        {"fsmode": "convolve"},
        {"fsmode": "invalid"},
        {"cleantype": "medmask"},
        {"cleantype": "invalid", "sigclip": 1.0},
        {"gain": "1"},
        {"gain": 0.001},
        {"satlevel": float("inf")},
        {"psfsize": None},
        {"invalid": True},
        {"invar": np.full((39, 53), 2.0, "f4")},
        {"inbkg": np.ones((39, 53), "f4")},
        {"inmask": np.zeros((2, 7), bool)},
    ],
)
def test_unchanged_delegated_failures_warnings_and_output(options):
    x = scene()
    truth = observe(original, x, **options)
    with rt.accelerate_ccdproc(fused_lacosmic=True) as s:
        assert observe(ac.detect_cosmics, x, **options) == truth
    assert s.detectors == s.detector_iterations == 0 and s.restored


def test_noncanonical_masks_signed_zero_layout_and_settings():
    x = scene()
    negzero = x.copy()
    negzero[-1, -1] = -0.0
    mask = (x > 65535).astype("u1") * 2
    for data, options in [(x.T, {}), (x.astype(">f8"), {}), (negzero, {}), (x, {"inmask": mask})]:
        expected = observe(original, data, **options)
        with rt.accelerate_ccdproc(fused_lacosmic=True) as s:
            assert observe(ac.detect_cosmics, data, **options) == expected
        assert s.detectors == 0
    with rt.accelerate_ccdproc(fused_lacosmic=True) as s, np.errstate(all="raise"):
        assert observe(ac.detect_cosmics, x) == observe(original, x)
    assert s.detectors == 0


def test_missing_arguments_alias_context_and_replacement(monkeypatch):
    x = scene()
    truth = state(original(x))
    with rt.accelerate_ccdproc(fused_lacosmic=True) as s:
        wrapper = ac.detect_cosmics
        assert wrapper is not original and original is ac.astroscrappy.detect_cosmics
        assert observe(wrapper) == observe(original)
        assert observe(wrapper, x, indat=x) == observe(original, x, indat=x)
        assert state(original(x)) == truth and s.separable_medians > 0
        with rt.use_backend("astropy"):
            assert state(wrapper(x)) == truth
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert state(pool.submit(copy_context().run, wrapper, x).result()) == truth
        assert state(Context().run(wrapper, x)) == truth
        with monkeypatch.context() as change:
            change.setattr(_native, "lacosmic", None)
            assert state(wrapper(x)) == truth
        assert not s.detectors
        assert state(wrapper(indat=x)) == truth and s.detectors == 1
    assert state(wrapper(x)) == truth and s.detectors == 1 and ac.detect_cosmics is original
    with monkeypatch.context() as change:
        change.setattr(ac.astroscrappy, "dilate3", lambda a: a)
        with rt.accelerate_ccdproc(fused_lacosmic=True):
            assert ac.detect_cosmics is original
    with pytest.raises(TypeError, match="fused_lacosmic must be a bool"):
        rt.accelerate_ccdproc(fused_lacosmic=1)
    with pytest.raises(ValueError, match="requires"):
        rt.accelerate_ccdproc(lacosmic=False, fused_lacosmic=True)
    try:
        with (
            pytest.raises(RuntimeError, match="replacement"),
            rt.accelerate_ccdproc(fused_lacosmic=True),
        ):
            ac.detect_cosmics = None
        assert ac.detect_cosmics is None
    finally:
        ac.detect_cosmics = original


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("point", [(4, 4), (95, 255), (96, 256), (101, 265)])
def test_adjacent_thresholds_from_expanded_reference(dtype, point):
    # The strict threshold must change the outcome on a single isolated spike.
    # Reconstruct its score using the C utilities on the actual doubled image.
    x = np.full((106, 270), 192.37, dtype)
    x[point] = 1983.4183
    gain, read = map(np.float32, (1.89, 11.33))
    electrons = (x * float(gain)).astype("f4")
    lap = ac.laplaceconvolve(ac.subsample(electrons))
    lap[lap < 0] = 0.0
    noise = np.sqrt(ac.sepmedfilt7(electrons + float(read * read)))
    s = ac.rebin(lap) / (2.0 * noise)
    residual = s - ac.sepmedfilt7(s)
    small = ac.sepmedfilt5(electrons)
    detail = (small - ac.sepmedfilt9(small)) / noise
    contrast = residual / np.maximum(detail, 0.01)
    for key, limit in (("sigclip", residual[point]), ("objlim", contrast[point])):
        for direction in (-1, 0, 1):
            value = limit if direction == 0 else np.nextafter(limit, np.float32(direction * np.inf))
            params = {key: value, "gain": gain, "readnoise": read, "niter": 1}
            truth = original(x, **params)
            assert bool(truth[0][point]) == (direction < 0)
            with rt.accelerate_ccdproc(fused_lacosmic=True) as scope:
                assert state(ac.detect_cosmics(x, **params)) == state(truth)
            assert scope.detectors == 1


def test_lower_sky_rank_with_a_fully_flagged_neighborhood():
    # The center has no usable repair neighbor. The global lower middle
    # differs from both the arithmetic mean and the upper middle.
    x = np.full((36, 40), 111.0, dtype="f4")
    x[:18] = 101.0
    x[0, :3] = 111.0
    x[18, 20] = 12040.0
    # Grow the square ring by one pixel. Only its center remains good
    # inside the 7x7 footprint, and the center is the sole cosmic ray.
    mask = np.zeros(x.shape, bool)
    mask[16:21, 18:23] = True
    mask[17:20, 19:22] = False
    good = np.sort(x[~ac.dilate3(mask)])
    assert len(good) == 1392 and tuple(good[695:697]) == (101.0, 111.0)
    params = dict(inmask=mask, niter=1)
    truth = original(x, **params)
    assert truth[0].sum() == 1 and truth[0][18, 20] and truth[1][18, 20] == 101.0
    with rt.accelerate_ccdproc(fused_lacosmic=True) as scope:
        assert state(ac.detect_cosmics(x, **params)) == state(truth)
    assert scope.detectors == 1


def test_upstream_injected_stars_and_cosmic_rays():
    from astroscrappy.tests.fake_data import make_fake_data

    # The upstream test imports from the compiled submodule directly.
    # Use its exact injected scene through the public binding as well.
    previous = np.random.get_state()
    try:
        x, injected = make_fake_data()
    finally:
        np.random.set_state(previous)
    settings = dict(readnoise=10.0, gain=1.0, sigclip=6, sigfrac=1.0)
    truth = original(x, **settings)
    with rt.accelerate_ccdproc(fused_lacosmic=True) as scope:
        mask, image = ac.detect_cosmics(x, **settings)
    assert scope.detectors == 1
    assert mask.tobytes() == injected.tobytes()
    assert state((mask, image)) == state(truth)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("persistent", [True, False])
def test_sparse_revisits_match_each_reference_iteration(dtype, persistent):
    # Saturated, masked and surviving hits cross 128 x 48 revisit cells,
    # initial tile seams, and a one-pixel last cell on both axes.
    x = np.full((193, 385), 300.0, dtype)
    mask = np.zeros(x.shape, bool)
    for y, j in [(47, 127), (48, 131), (95, 255), (96, 256), (182, 374)]:
        x[y, j : j + 2] = (20103, 1357)
        x[y + 1, j] = 4349
    x[143:147, 127:132] = 90000
    mask[47, 126] = True
    x[1, 0] = x[-1, -1] = 18274
    radius = 3 if persistent else 2
    x[96 - radius : 97 + radius, 128 - radius : 129 + radius] = 29000
    x[96, 128] = 55000
    x.flags.writeable = mask.flags.writeable = False
    before = state((x, mask))
    # Count passes from stock's own per-iteration diagnostics. Verbose
    # printing itself is unsupported by the accelerated route.
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        original(x, niter=16, inmask=mask, verbose=True)
    passes = stream.getvalue().count("Iteration ")
    assert 1 < passes <= 16
    if persistent:
        assert passes == 16
    else:
        assert passes < 16
    for n in sorted({1, 2, 3, passes, 16}):
        expected = observe(original, x, niter=n, inmask=mask)
        with rt.accelerate_ccdproc(fused_lacosmic=True) as run:
            result = observe(ac.detect_cosmics, x, niter=n, inmask=mask)
        assert result == expected and before == state((x, mask))
        assert run.detectors == 1 and run.detector_iterations == min(passes, n)
        assert run.restored and ac.detect_cosmics is original


@pytest.mark.parametrize("seed", range(8))
def test_disjoint_clusters_and_overlapping_repair_windows(seed):
    rng = np.random.default_rng(331000 + seed)
    h, w = rng.integers(135, 203), rng.integers(280, 433)
    x = rng.normal(450, 4, (h, w)).astype("f4" if seed % 2 else "f8")
    # The same neighborhood can cross a tile edge and a cell corner.
    # Small changes in exclusion order then affect the second-pass mean.
    for y, j in [(48, 128), (96, 256), (h - 7, w - 8), (6, 6)]:
        dy, dx = rng.integers(-5, 6, (2, 24))
        x[y + dy, j + dx] = rng.uniform(950, 53000, 24)
    mask = rng.random(x.shape) < 0.001
    before = state((x, mask))
    options = dict(inmask=mask, gain=1.11, readnoise=4.75, sigclip=4.5)
    for n in (1, 2, 4):
        expected = original(x, niter=n, **options)
        assert 0 < expected[0].sum() < x.size / 50
        with rt.accelerate_ccdproc(fused_lacosmic=True) as run:
            actual = ac.detect_cosmics(x, niter=n, **options)
        assert state(actual) == state(expected)
        assert run.detectors == 1 and run.restored and state((x, mask)) == before
