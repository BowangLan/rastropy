"""Pinned Kepler-69 outliers and generated quantity benchmarks."""

import hashlib
import warnings
from pathlib import Path

import numpy as np

FLUX_CASES = {
    "flux_clip32": "Cosmic-ray rejection in byte-swapped float32 count rates",
    "flux_clip64": "Cosmic-ray rejection in native float64 count rates",
}
KEPLER_CASES = {
    "kepler_outliers": "Lightkurve remove_outliers on 17 Kepler-69 quarters",
    "kepler_outliers_io": "FITS reading and Lightkurve remove_outliers on 17 Kepler-69 quarters",
}

# Byte identities from the public MAST download log in development209.
_PRODUCTS = {
    "kplr008692861-2009166043257_llc.fits": (
        192960,
        "0c52e3aafce172d2c99b0087cc96f4c0e908968e415ad94d1cbc2e3fdf21710e",
    ),
    "kplr008692861-2009259160929_llc.fits": (
        466560,
        "305e5eaaca935c39666435e9da271af166aa617f22c0e32e5773561a056cfa8d",
    ),
    "kplr008692861-2009350155506_llc.fits": (
        466560,
        "563b1a60ff2d2d5ed325c93af77b11954c8c483fa98ca3cda6a1852fe1f19189",
    ),
    "kplr008692861-2010078095331_llc.fits": (
        469440,
        "3f4c0cae0cd9e104389a1ff44ce7c4375864b9029f9969ff5095543e17c2a6b7",
    ),
    "kplr008692861-2010174085026_llc.fits": (
        492480,
        "32463d0fa33da7d2a41b02a5541a19b2943b68ea5ceb3a153860361ac40af07c",
    ),
    "kplr008692861-2010265121752_llc.fits": (
        469440,
        "8894f3d91c32e33fcdb0f023b64a7671b8fff5c023b2c21e05277cd8dfa8b9be",
    ),
    "kplr008692861-2010355172524_llc.fits": (
        466560,
        "e2508c18b15866cd81a9fcb986157ccd10abb8ece57cda802ba80320990dd67b",
    ),
    "kplr008692861-2011073133259_llc.fits": (
        357120,
        "2a91205f2f40e494da7fea65d7932e54735ac67bedc5584e87f8e9f685ad11c0",
    ),
    "kplr008692861-2011177032512_llc.fits": (
        506880,
        "e0b63002b079484001410752ab27b192f6e67e9690ac3b0679e584fa92538ce7",
    ),
    "kplr008692861-2011271113734_llc.fits": (
        486720,
        "26bc878a4c0378c43917f06396ca680d4935622f8a212b4ecccd10c20e6a34c7",
    ),
    "kplr008692861-2012004120508_llc.fits": (
        506880,
        "8317611d9c5ec218c6f46c99edf9bcdc2e7b209dbe2cbb76970a0def15d0c3c5",
    ),
    "kplr008692861-2012088054726_llc.fits": (
        434880,
        "c7a50f20bab2aa8f5f38021da253bb74dc7bd3410ee40ef95ffe0e3448a6beab",
    ),
    "kplr008692861-2012179063303_llc.fits": (
        472320,
        "71cc4b59b707bbb5e8d69584d6fb08819b5b6977da12f70a382302cded732b33",
    ),
    "kplr008692861-2012277125453_llc.fits": (
        506880,
        "75013895c6eaf676e842d91bbfc39ff5c089f0aaa91306cfeb4341b0c9405501",
    ),
    "kplr008692861-2013011073258_llc.fits": (
        506880,
        "593b12206494a8e7d427f9610a6623741ab24b8a1327b056024a87ab29d09119",
    ),
    "kplr008692861-2013098041711_llc.fits": (
        449280,
        "16d16d1c2c6bc7717d6c9d31997170e8a1ad25b3804e506b180fe18ad7f5f6a4",
    ),
    "kplr008692861-2013131215648_llc.fits": (
        187200,
        "72fe0b77e2f20e319a350f33b025ab799973386ee7fa533f7c1da4cac402ee36",
    ),
}


def kepler_inputs(directory):
    if directory is None:
        raise ValueError("Kepler outlier cases require --kepler-dir")
    result = {}
    for name, (size, expected) in _PRODUCTS.items():
        path = Path(directory).resolve() / name
        if not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"missing or wrong size Kepler product {name}")
        with path.open("rb") as stream:
            check = hashlib.file_digest(stream, "sha256").hexdigest()
        if check != expected:
            raise ValueError(f"changed Kepler product {name}")
        result[name] = dict(path=str(path), bytes=size, sha256=check)
    return result


def flux_case(name, n, rng):
    from astropy import stats
    from astropy import units as u

    import rastropy.stats

    from .workloads import Workload

    # The input is generated, with no reuse of observed fluxes.
    dtype = ">f4" if name == "flux_clip32" else "<f8"
    values = rng.normal(47000.0, 9.0, n).astype(dtype)
    values[::97] += 130
    values[::701] = np.nan
    data = u.Quantity(values, u.electron / u.s, copy=False)

    def run(call):
        # This is the suppression policy in LightCurve.remove_outliers.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result, lo, hi = call(data, sigma=5.0, return_bounds=True)
        return dict(data=result.data, mask=result.mask, low=lo, high=hi)

    return Workload(
        name,
        lambda: run(stats.sigma_clip),
        lambda: run(rastropy.stats.sigma_clip),
        n,
        rtol=0,
        atol=0,
        description=FLUX_CASES[name],
        category="statistics",
        fixture_metadata=dict(
            project_votes=0,
            observations=False,
            rows=n,
            dtype=dtype,
            unit="electron / s",
            injected_stride=97,
            missing_stride=701,
            warning_policy="ignore inside both calls",
            scope=False,
        ),
    )


def _selected(curve):
    kept, removed = curve.remove_outliers(return_mask=True)
    out = dict(
        removed=removed,
        jd1=kept.time.jd1,
        jd2=kept.time.jd2,
        index_rows=np.asarray(kept.time.info.indices[0].index.data.row_index),
    )
    # The original masked columns contain values behind masked cadences.
    for key in ("flux", "flux_err", "quality", "cadenceno"):
        col = kept[key]
        out[key] = np.asarray(col)
        out[key + "_mask"] = np.ma.getmaskarray(col)
    return out


def kepler_case(name, directory):
    import lightkurve as lk

    import rastropy as r

    from .workloads import Workload

    if lk.__version__ != "2.6.0":
        raise RuntimeError("Kepler replay requires Lightkurve 2.6.0")
    inputs = kepler_inputs(directory)
    paths = [v["path"] for v in inputs.values()]
    include_io = name == "kepler_outliers_io"
    prepared = None if include_io else [lk.read(p) for p in paths]

    def reference():
        return [_selected(lk.read(p) if include_io else prepared[i]) for i, p in enumerate(paths)]

    def scoped():
        with r.accelerate_sigma_clip() as clips, r.accelerate_indexed_slicing() as labels:
            results = reference()
        # A fallback in any quarter invalidates a claimed combined measurement.
        if (
            not clips.restored
            or not labels.restored
            or clips.declined
            or clips.accepted != len(paths)
            or labels.fallbacks
            or labels.counts.get("accepted", 0) != len(paths) * (2 if include_io else 1)
        ):
            raise RuntimeError(
                f"incomplete Kepler acceleration: {clips.accepted}, {labels.snapshot()}"
            )
        return results

    return Workload(
        name,
        reference,
        scoped,
        65031,
        rtol=0,
        atol=0,
        description=KEPLER_CASES[name],
        category="timeseries",
        fixture_metadata=dict(
            project_votes=0,
            observations=True,
            lightkurve=lk.__version__,
            quarters=len(paths),
            files=list(inputs),
            io_timed=include_io,
            method="LightCurve.remove_outliers(return_mask=True)",
            warning_policy="Lightkurve internal suppression, external warnings compared",
            expected_native_clips=17,
            expected_native_indices=34 if include_io else 17,
            scope_constructor_entry_call_exit_inside_candidate_clock=True,
            lightcurve_module_sha256=hashlib.sha256(
                Path(lk.lightcurve.__file__).read_bytes()
            ).hexdigest(),
        ),
    )
