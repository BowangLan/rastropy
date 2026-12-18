"""Compare time-binned scatter on all 17 pinned Kepler-69 FITS light curves."""

import hashlib
import json
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample

import rastropy as rt

STUDIES = Path(__file__).resolve().parents[1]


def load():
    rows = []
    for name, h in json.loads((STUDIES / "development215/notebook/data.json").read_bytes()).items():
        if name.endswith(".fits"):
            file = STUDIES / "development209/raw" / name
            assert hashlib.sha256(file.read_bytes()).hexdigest() == h
            with fits.open(file) as hdus:
                header = hdus[1].header
                assert (
                    header["BJDREFI"] == 2454833
                    and header["BJDREFF"] == 0
                    and header["TIMESYS"] == "TDB"
                )
                rows.append(
                    tuple(hdus[1].data[k].copy() for k in ("TIME", "PDCSAP_FLUX", "SAP_QUALITY"))
                )
    assert len(rows) == 17
    return tuple(np.concatenate(parts) for parts in zip(*rows, strict=True))


def stamp(*arrays):
    digest = hashlib.sha256()
    for a in arrays:
        digest.update(repr((type(a).__name__, a.shape, a.dtype.str, a.strides)).encode())
        digest.update(np.asarray(a).tobytes())
    return digest.hexdigest()


def verify(data, filtered, fn):
    t, flux, flags = data
    keep = np.isfinite(t)
    if filtered:
        keep &= (flags == 0) & np.isfinite(flux)

    def run(enabled):
        time = Time(2454833.0, t[keep], format="jd", scale="tdb")
        ts = TimeSeries(time=time)
        ts["signal"] = flux[keep] * (u.electron / u.s)
        ts["samples"] = flux[keep].copy()
        ts.meta = {"target": "Kepler-69"}

        def current():
            return stamp(ts.time.jd1, ts.time.jd2, ts["signal"], ts["samples"])

        before = current()
        assert ts["signal"].dtype == np.float32 and ts["samples"].dtype == np.float32
        original = downsample.reduceat
        with (
            warnings.catch_warnings(record=True) as observed,
            rt.accelerate_downsampling() if enabled else nullcontext() as scope,
        ):
            warnings.simplefilter("always")
            result = aggregate_downsample(ts, time_bin_size=6 * u.hour, aggregate_func=fn)
        assert current() == before and original is downsample.reduceat
        assert result["signal"].unit == u.electron / u.s
        assert result.time_bin_start.scale == "tdb"
        units = result.time_bin_size
        samples = result["samples"]
        mask = np.ma.getmaskarray(samples)
        values = result["signal"].value
        assert np.isnan(values[mask]).all()
        assert samples.data[~mask].tobytes() == values[~mask].tobytes()
        numbers = dict(
            inputs=before,
            samples=len(ts),
            missing=int(np.isnan(flux[keep]).sum()),
            outputs=stamp(
                result.time_bin_start.jd1,
                result.time_bin_start.jd2,
                units,
                result["signal"],
                samples.data,
                mask,
            ),
            bins=len(result),
            omitted=int(mask.sum()),
            invalid=int(np.isnan(values[~mask]).sum()),
            unit=str(units.unit),
            names=result.colnames,
            meta=result.meta,
            warnings=len(observed),
        )
        messages = [(w.category, str(w.message), Path(w.filename).name, w.lineno) for w in observed]
        return numbers, messages, scope.snapshot() if enabled else None

    a, m, _ = run(False)
    b, n, report = run(True)
    assert a == b and m == n
    assert report["restored"] and not report["issues"]
    assert report["counts"][fn.__name__] == 2
    assert report["counts"]["all_nan_original_groups"] == b["invalid"] * 2
    return dict(
        **a,
        accepted=report["counts"]["accepted"],
        fallbacks=report["fallbacks"],
        replayed=report["counts"]["all_nan_original_groups"],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = load()
    checks = {
        style: {fn.__name__: verify(data, filtered, fn) for fn in (np.nanstd, np.nanvar)}
        for style, filtered in (("finite_times", False), ("quality_zero", True))
    }
    print(json.dumps(checks, sort_keys=True, indent=2))
