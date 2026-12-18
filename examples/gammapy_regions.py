"""Select energy bands from a synthetic background region using Gammapy alone."""

import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
from gammapy.maps import MapAxis, RegionGeom, RegionNDMap, WcsGeom
from regions import CircleSkyRegion


def background():
    region = None
    for ra in np.linspace(83.1, 84.1, 12):
        center = SkyCoord(ra, 22.01, unit="deg")
        aperture = CircleSkyRegion(center, Angle(90, u.arcsec))
        region = aperture if region is None else region | aperture
    energy = MapAxis.from_energy_bounds("0.1 TeV", "40 TeV", nbin=27, name="energy")
    wcs = WcsGeom.create(skydir=(83.6, 22.01), width=1.5, binsz=0.025, frame="icrs").wcs
    geom = RegionGeom(region, axes=[energy], wcs=wcs)
    return RegionNDMap(geom=geom, data=np.arange(1, 28).reshape(27, 1, 1))


if __name__ == "__main__":
    cube = background()
    for start in range(0, 27, 3):
        band = cube.slice_by_idx({"energy": slice(start, start + 3)})
        edges = band.geom.axes["energy"].edges.to_value(u.TeV)
        print(f"{edges[0]:.6f}–{edges[-1]:.6f} TeV   {band.data.sum()} counts")
        band.geom.region.meta["label"] = "selected"
        assert "label" not in cube.geom.region.meta
