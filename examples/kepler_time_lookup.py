"""Recover Kepler-69 photometry for a list of exact event timestamps."""

import argparse
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.time import Time
from astropy.timeseries import TimeSeries


def read_exposures(paths):
    """Keep finite TIME values. Preserve all quality bits and flux NaNs."""
    parts = []
    for path in paths:
        with fits.open(path, memmap=False) as hdus:
            head, data = hdus[1].header, hdus[1].data
            if (head["TIMESYS"], head["BJDREFI"], head["BJDREFF"], head["TIMEUNIT"]) != (
                "TDB",
                2454833,
                0.0,
                "d",
            ):
                raise ValueError("Expected Kepler TDB days relative to JD 2454833")
            columns = ("TIME", "CADENCENO", "SAP_FLUX", "PDCSAP_FLUX", "SAP_QUALITY")
            parts.append([np.asarray(data[c]) for c in columns])
    offsets, cadence, sap, corrected, quality = (
        np.concatenate(v) for v in zip(*parts, strict=True)
    )
    ok = np.isfinite(offsets)
    # Passing separate parts avoids rounding away the sub-day timestamp.
    times = Time(2454833.0, offsets[ok], format="jd", scale="tdb")
    flux_unit = u.electron / u.s
    series = TimeSeries(
        time=times,
        data={
            "cadence": cadence[ok],
            "sap": sap[ok] * flux_unit,
            "corrected": corrected[ok] * flux_unit,
            "quality": quality[ok],
        },
    )
    return series


def events(series):
    """Kepler Archive Manual, Table 2-3, bit 8 in SAP_QUALITY."""
    return (series["quality"] & 128) != 0


def recover(series, timestamps):
    """Preserve the external event order and every matching cadence."""
    return series.loc[list(timestamps)]


def export(paths, output, *, direct=False):
    """Use the flags to supply an example event list, then write the matched rows."""
    series = read_exposures(paths)
    selected = events(series)
    if direct:
        # When row alignment is already known there is no need to search.
        subset = series[selected]
    else:
        subset = recover(series, series.time[selected])
    subset.write(output, format="ascii.ecsv")
    return subset


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    selected = export(args.files, args.output)
    print(f"Wrote {len(selected)} flagged cadences to {args.output}")
