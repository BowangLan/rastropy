"""Show both calls and the scope used in the measured examples."""

from textwrap import indent

from docs.benchmarks.development378.tasks import CASES

FITS = "from astropy.io import fits"
TABLE = "from astropy.table import Table"
UNITS = "from astropy import units as u"

IMPORTS = {
    "open": FITS,
    "read": TABLE,
    "getdata": FITS,
    "table": TABLE,
    "header": FITS,
    "sky": "from astropy.coordinates import SkyCoord",
    "getval": FITS,
    "wcs": "from astropy.wcs import WCS",
    "info": FITS,
    "scalar": UNITS,
    "unit": UNITS,
    "collect": UNITS,
}
ARGUMENTS = {
    "open": "paths",
    "read": "path",
    "getdata": "paths",
    "table": "records",
    "header": "paths",
    "sky": "ra, dec",
    "getval": "paths",
    "wcs": "headers",
    "info": "paths",
    "scalar": "values",
    "unit": "words",
    "collect": "points",
}


def scopes(key):
    result = ["accelerate_" + CASES[key].scope + ("(unsigned=True)" if key == "getdata" else "()")]
    if key == "table":
        result.append("accelerate_fits_text()")
    return result


def setup(key):
    return IMPORTS[key] + "\nimport rastropy as rt"


def operation(key, var):
    if key == "open":
        return (
            f"{var} = []\nfor path in paths:\n    with fits.open(path) as hdus:\n"
            f"        {var}.extend((\n            hdus[1].data,\n"
            "            hdus[2].data,\n        ))"
        )
    if key == "info":
        return "for path in paths:\n    fits.info(path)"
    if key == "unit":
        return (
            f"{var} = []\nfor word in words:\n    try:\n        {var}.append(u.Unit(word))\n"
            f"    except ValueError as exc:\n        {var}.append((\n"
            "            type(exc).__name__,\n            str(exc),\n        ))"
        )
    value = {
        "read": "Table.read(path)",
        "getdata": "[fits.getdata(path) for path in paths]",
        "table": "Table(records)",
        "header": "[fits.getheader(path, 1) for path in paths]",
        "sky": "SkyCoord(ra=ra, dec=dec)",
        "getval": '[fits.getval(path, "DETECTOR") for path in paths]',
        "wcs": "[WCS(header) for header in headers]",
        "scalar": "[u.Quantity(value, u.deg) for value in values]",
        "collect": "u.Quantity(points, u.deg)",
    }
    return f"{var} = " + value[key]


def action(key, arm):
    if arm == "stock":
        return operation(key, "original")
    if arm != "current":
        raise ValueError(arm)
    sc = scopes(key)
    clause = "with rt." + sc[0] + ":\n"
    if len(sc) == 2:
        clause = f"with (\n    rt.{sc[0]},\n    rt.{sc[1]},\n):\n"
    return clause + indent(operation(key, "fast"), "    ")


def examples(key):
    return dict(setup=setup(key), stock=action(key, "stock"), current=action(key, "current"))
