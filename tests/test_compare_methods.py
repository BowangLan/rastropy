"""Check the routes shown by the offline README example, including fallback."""

import sys

import astropy
import erfa
import numpy as np
import pytest
from astropy import stats
from astropy.coordinates import Angle, CartesianRepresentation, SkyCoord, SphericalRepresentation
from astropy.table.groups import TableGroups
from astropy.time import Time
from astropy.wcs import WCS

import rastropy as rt
from examples.compare_methods import compare
from rastropy import _native

DIRECT = {"table.index_lookup", "table.index_lookup.rows", "table.gather.records"}
ROUTES = {
    "corners": {"wcs.init"},
    "flux": {"table.time_lookup"},
    "julian_dates": {"time.input", "time.output"},
    "jackknife": {"stats.jackknife_stats"},
    "ordered_series": {"time.argsort"},
    "shuffled_series": set(),
    "positions": {"coordinates.SkyCoord.__init__"},
    "latitude_cut": {"coordinates.SkyCoord.__init__"},
    "rotate": {"coordinates.CartesianRepresentation.transform"},
    "packed_norm": set(),
    "polar": {"coordinates.SphericalRepresentation.from_cartesian", "coordinates.Angle._wrap_at"},
    "reconstruct": {"coordinates.SphericalRepresentation.to_cartesian"},
    "minimum": {"table.groups.aggregate"},
    "maximum": {"table.groups.aggregate"},
    "scatter": {"table.groups.aggregate"},
    "nearby_names": {"column.argsort"},
    "shuffled_names": set(),
    "catalog_names": DIRECT | {"table.index_lookup.runs"},
    "native_ids": DIRECT,
    "fits_ids": DIRECT,
    "read_table": {"fits.table_read"},
    "read_missing": set(),
    "write_table": {"fits.table_write"},
}


@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_chart_examples(backend, monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    geometry = (
        CartesianRepresentation.norm,
        CartesianRepresentation.transform,
        SphericalRepresentation.from_cartesian,
        SphericalRepresentation.to_cartesian,
    )
    aggregate = TableGroups.aggregate
    original = WCS.__init__, Time.argsort, stats.jackknife_stats, Angle.__new__, SkyCoord.__init__
    with rt.use_backend(backend):
        observed = {
            name: {op for op, used, _ in calls if used == "rust"} for name, calls in compare()
        }
    assert (
        WCS.__init__,
        Time.argsort,
        stats.jackknife_stats,
        Angle.__new__,
        SkyCoord.__init__,
    ) == original
    assert geometry == (
        CartesianRepresentation.norm,
        CartesianRepresentation.transform,
        SphericalRepresentation.from_cartesian,
        SphericalRepresentation.to_cartesian,
    )
    assert TableGroups.aggregate is aggregate
    assert list(observed) == list(ROUTES)
    if backend == "astropy":
        assert not any(observed.values())
    elif (
        sys.version_info[:2] == (3, 12)
        and (astropy.__version__, np.__version__, erfa.__version__) == ("7.2.4", "2.5.5", "2.0.1.5")
        and erfa.version.erfa_version == "2.0.1"
        and _native.short_stack_fp_supported()
    ):
        assert observed == ROUTES
    else:
        assert not observed["shuffled_series"]
        assert not observed["shuffled_names"]
