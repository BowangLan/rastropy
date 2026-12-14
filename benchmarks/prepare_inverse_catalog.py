"""Offline full-row SDSS redshift extraction into a derived benchmark FITS."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
from astropy.io import fits

from .prepare_sdss_dr7 import EXPECTED_ROWS, digest, parse, stamp

SOURCE_SHA256 = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
DECODED_SHA256 = "bb5744092e21af5a06ee9b7bfec82b08b17487ebe0e7ac1f464f603cb53b551f"


def prepare(source, output):
    source, output = Path(source), Path(output)
    if output.exists():
        raise ValueError("fresh output directory required")
    before = stamp(source)
    values, integrity = parse(source, SOURCE_SHA256)
    if integrity["decoded_sha256"] != DECODED_SHA256:
        raise ValueError("decoded catalog differs from the pinned original")
    # Separate tokenizer/converter, every row and original float32 precision.
    with gzip.open(source, "rb") as stream:
        independent = np.loadtxt(stream, skiprows=80, usecols=(3,), dtype="<f4")
    if values.shape != (EXPECTED_ROWS,) or not np.array_equal(
        values.view("<u4"), independent.view("<u4")
    ):
        raise ValueError("independent original-row extraction differs")
    if stamp(source) != before or digest(source) != SOURCE_SHA256:
        raise ValueError("original input changed during preparation")

    output.mkdir(parents=True, exist_ok=False)
    catalog = output / "sdss-dr7qso-all-redshifts.fits"
    table = fits.BinTableHDU.from_columns([fits.Column(name="z", format="E", array=values)])
    table.header["ORIGIN"] = "SDSS DR7 quasar redshifts; derived extraction"
    table.header["REFERENC"] = "Schneider et al. 2010, AJ 139, 2360"
    table.header["SRC_SHA"] = SOURCE_SHA256
    fits.HDUList([fits.PrimaryHDU(), table]).writeto(catalog, checksum=True)
    with fits.open(catalog, memmap=False, checksum=True) as hdus:
        hdus.verify("exception")
        if any(h.verify_checksum() != 1 or h.verify_datasum() != 1 for h in hdus):
            raise ValueError("derived FITS checksum failed")
        restored = np.asarray(hdus[1].data["z"], dtype="<f4")
        if not np.array_equal(restored.view("<u4"), values.view("<u4")):
            raise ValueError("derived FITS changed original float32 values or order")
        storage_dtype = hdus[1].data["z"].dtype.str
    if stamp(source) != before or digest(source) != SOURCE_SHA256:
        raise ValueError("original input changed while writing derived FITS")
    result = {
        "source": {
            "path": str(source.resolve()),
            "bytes": source.stat().st_size,
            "sha256": SOURCE_SHA256,
            **integrity,
        },
        "derived_catalog": {
            "path": str(catalog.resolve()),
            "bytes": catalog.stat().st_size,
            "sha256": digest(catalog),
            "HDU": 1,
            "column": "z",
            "rows": EXPECTED_ROWS,
            "FITS_storage_dtype": storage_dtype,
            "canonical_redshift_dtype": values.dtype.str,
            "canonical_redshift_sha256": hashlib.sha256(values.tobytes()).hexdigest(),
        },
        "selection": "none; every original row in original order; no replication",
        "independent_tokenizer_bitwise_equal": True,
        "FITS_roundtrip_bitwise_equal": True,
        "FITS_checksums_passed": True,
        "redshifts_are_observed": True,
        "future_inverse_target_quantities_are_derived": True,
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "project_votes": 0,
        "population_coverage_claim": False,
    }
    with (output / "preparation.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.input, args.output)))


if __name__ == "__main__":
    main()
