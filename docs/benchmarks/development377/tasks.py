"""Published FITS tables, fixed shapes and named calls for the mask comparison."""

import hashlib
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import require

HERE = Path(__file__).resolve().parent


class Catalog(NamedTuple):
    label: str
    filename: str
    size: int
    sha256: str
    header: int
    start: int
    rows: int
    stride: int
    fields: int
    hdu: int | str | None = None
    ra: str = "RA"
    dec: str = "DEC"

    @property
    def inputs(self):
        return dict(name=self.filename, bytes=self.size, sha256=self.sha256, rows=self.rows)

    @property
    def nbytes(self):
        return self.stride * self.rows


DESI = (
    "redrock-sv3-dark-26065.fits",
    3841920,
    "b1191b555b01ba13a79caa90035dd06e7f853a73b5834d349739f8781fb6df46",
)
CATALOGS = {
    "fibers": Catalog(
        "DESI · fiber map",
        *DESI,
        601920,
        616320,
        3466,
        341,
        70,
        "FIBERMAP",
        "TARGET_RA",
        "TARGET_DEC",
    ),
    "exposures": Catalog(
        "DESI · exposures",
        *DESI,
        1800000,
        1805760,
        9594,
        162,
        26,
        "EXP_FIBERMAP",
        "FIBER_RA",
        "FIBER_DEC",
    ),
    "standard": Catalog(
        "SDSS · DR12 sample",
        "prefix.fits",
        3493440,
        "f95e35a43018c1804ebe3274cfd2e7a36392d49218e6fa2f8a544cd492add09b",
        8640,
        17280,
        16384,
        212,
        23,
    ),
    "medium": Catalog(
        "SDSS · DR12 superset",
        "Superset_DR12Q.fits",
        115951680,
        "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84",
        8640,
        17280,
        546856,
        212,
        23,
    ),
    "fermi": Catalog(
        "Fermi · LAT events",
        "events.fits",
        370154880,
        "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0",
        2880,
        20160,
        3776789,
        98,
        23,
        1,
    ),
    "legacy": Catalog(
        "Legacy · DR9 sweep",
        "sweep-180p045-190p050.fits",
        904775040,
        "d14a979bc23ca5977c6f9181256453543a6f353ab55f5651113afc18ded181c4",
        17280,
        40320,
        2014996,
        449,
        115,
    ),
    "large": Catalog(
        "SDSS · DR16Q",
        "DR16Q_v4.fits",
        1718484480,
        "8dfc18a580dc137ca9a729ea7febc491aff61eea4953b91fc480ef7e85b70f6e",
        2880,
        34560,
        750414,
        2290,
        183,
    ),
    "super": Catalog(
        "SDSS · DR16 superset",
        "DR16Q_Superset_v3.fits",
        2482200000,
        "f36ae9e4e6e6697a43ab20b744c04abf5111496efee8da6a5b44d430c00777d0",
        2880,
        20160,
        1440615,
        1723,
        97,
    ),
}


def check_file(path, case):
    require(path.name == case.filename and path.stat().st_size == case.size, "input size")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == case.sha256, "input hash")
    return case.inputs
