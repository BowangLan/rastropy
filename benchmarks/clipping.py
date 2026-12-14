"""Original Astropy class calls and optional observed Photutils consumers."""

import hashlib
from pathlib import Path

import numpy as np

CLASS_CASES = {
    "clip_object": "SigmaClip on sky samples with cosmic rays and detector flags",
    "clip_statistics": "SigmaClippedStats background estimation with robust dispersion",
}
PHOTO_CASES = {
    "photutils_detection": "Photutils global threshold map and connected-source segmentation",
    "photutils_annuli": "Photutils annular aperture sky statistics and sums",
}


def _from_fits(path):
    from astropy.io import fits

    with fits.open(path, memmap=False) as hdus:
        pixels = hdus[0].data
        if pixels is None or pixels.ndim != 2:
            raise ValueError("image FITS primary HDU must contain a 2D image")
        return pixels.astype(np.float64)


def _photutils(name, data, metadata):
    import photutils
    from astropy.stats import SigmaClip

    if photutils.__version__ != "3.1.1":
        raise RuntimeError("use the measured Photutils 3.1.1 API")
    # Bind the external consumer, which is outside the runner's project digest.
    root = Path(photutils.__file__).resolve().parent
    digest = hashlib.sha256()
    for source in sorted(root.rglob("*")):
        if source.suffix in {".py", ".so", ".pyd"}:
            digest.update(source.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(source.read_bytes()).digest())
    metadata.update(photutils=photutils.__version__, photutils_source_sha256=digest.hexdigest())
    if name == "photutils_detection":
        from photutils.segmentation import detect_sources, detect_threshold

        def detect():
            clip = SigmaClip()
            threshold = detect_threshold(data, 3, sigma_clip=clip)
            sources = detect_sources(data, threshold, 5)
            if sources is None:
                raise ValueError("expected at least one detection in the observed fixture")
            return dict(
                threshold=threshold,
                labels=sources.data,
                count=int(sources.n_labels),
                iterations=clip._niterations,
                low=clip._min_value,
                high=clip._max_value,
            )

        return detect

    from photutils.aperture import ApertureStats, CircularAnnulus

    if min(data.shape) < 725:
        raise ValueError("annular grid requires an image of at least 725 by 725 pixels")
    positions = np.mgrid[100:750:60, 100:750:60].reshape(2, -1).T
    annuli = CircularAnnulus(positions, 12, 24)
    metadata.update(apertures=len(positions), radii_pixels=[12, 24])

    def measure():
        stats = ApertureStats(data, annuli, sigma_clip=SigmaClip(), sum_method="center")
        return dict(median=stats.median, std=stats.std, sum=stats.sum)

    return measure


def clipping_workload(name, n, rng, image_fits):
    from astropy.stats import SigmaClip, SigmaClippedStats

    import rastropy as r

    from .workloads import Workload

    metadata = dict(
        project_votes=0,
        scope_constructor_entry_call_exit_inside_candidate_clock=True,
        fits_input=image_fits is not None,
    )
    if image_fits is not None:
        data = _from_fits(image_fits)
        metadata.update(shape=list(data.shape), cast_to_float64=True, io_timed=False)
    elif name in PHOTO_CASES:
        raise ValueError("Photutils cases require --image-fits")
    else:
        data = rng.normal(1000, 5, n)
        data[::73] += 250
        flags = rng.random(n) < 0.02
        data[flags] = np.nan
        data = np.ma.MaskedArray(data, mask=flags)
        metadata.update(observations=False, rows=n, masked=int(flags.sum()), injected_stride=73)
    if name in PHOTO_CASES:
        reference = _photutils(name, data, metadata)
        description = PHOTO_CASES[name]
    elif name == "clip_object":

        def reference():
            clip = SigmaClip()
            result, low, high = clip(data, return_bounds=True)
            return dict(
                values=result.data,
                mask=result.mask,
                low=low,
                high=high,
                iterations=clip._niterations,
            )

        description = CLASS_CASES[name]
    elif name == "clip_statistics":

        def reference():
            stats = SigmaClippedStats(data, stdfunc="mad_std")
            return dict(
                survivors=stats.data,
                mean=stats.mean(),
                median=stats.median(),
                std=stats.std(ddof=1),
            )

        description = CLASS_CASES[name]
    else:
        raise ValueError(name)

    def candidate():
        with r.accelerate_sigma_clip():
            return reference()

    return Workload(
        name,
        reference,
        candidate,
        data.size,
        rtol=0,
        atol=0,
        description=description,
        category="imaging" if image_fits else "statistics",
        fixture_metadata=metadata,
    )
