"""One primary workload per selected spelling, plus a batch Quantity comparison."""

from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
STARS = 546856
SAMPLE = 4096


class Case(NamedTuple):
    name: str
    scope: str
    function: str
    group: str
    size: int
    unit: str
    label: str

    @property
    def api(self):
        return "astropy." + self.name


CASES = {
    "open": Case(
        "io.fits.open",
        "fits_open",
        "open_images",
        "jwst",
        15,
        "files",
        "Read science and error planes",
    ),
    "read": Case(
        "table.Table.read",
        "fits_tables",
        "read_catalog",
        "dr12",
        STARS,
        "rows",
        "Read a FITS table",
    ),
    "getdata": Case(
        "io.fits.getdata",
        "fits_getdata",
        "unsigned_images",
        "m13",
        5,
        "images",
        "Read unsigned CCD images",
    ),
    "table": Case(
        "table.Table",
        "table_records",
        "copy_records",
        "dr12",
        STARS,
        "rows",
        "Copy FITS records and decode text",
    ),
    "header": Case(
        "io.fits.getheader",
        "fits_getheader",
        "science_headers",
        "jwst",
        15,
        "headers",
        "Read editable science headers",
    ),
    "sky": Case(
        "coordinates.SkyCoord",
        "coordinates",
        "positions",
        "dr12",
        STARS,
        "positions",
        "Build ICRS coordinates",
    ),
    "getval": Case(
        "io.fits.getval",
        "fits_getval",
        "detectors",
        "jwst",
        15,
        "files",
        "Get one detector name per file",
    ),
    "wcs": Case(
        "wcs.WCS", "wcs_headers", "projections", "tess", 20, "headers", "Build sky projections"
    ),
    "info": Case(
        "io.fits.info",
        "fits_info",
        "print_summaries",
        "jwst",
        15,
        "files",
        "Print extension summaries",
    ),
    "scalar": Case(
        "units.Quantity",
        "quantities",
        "scalar_degrees",
        "dr12",
        SAMPLE,
        "scalars",
        "Attach units to individual numbers",
    ),
    "unit": Case(
        "units.Unit",
        "unit_parsing",
        "parse_units",
        "words",
        102,
        "strings",
        "Parse public unit literals",
    ),
    "collect": Case(
        "units.Quantity",
        "quantities",
        "collect_degrees",
        "dr12",
        SAMPLE,
        "values",
        "Combine individual measurements",
    ),
}
PRIMARY = tuple(t for t in CASES if t != "collect")
TASKS = tuple(CASES)
