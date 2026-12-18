"""Copy a sky projection before changing the reference pixel in a cutout."""

from astropy.wcs import WCS

source = WCS(naxis=2)
source.wcs.ctype = ["RA---TAN", "DEC--TAN"]
source.wcs.crval = [83.63, 22.01]
source.wcs.crpix = [32.5, 32.5]
source.wcs.cdelt = [-0.01, 0.01]
source.pixel_shape = (64, 64)
center = source.pixel_to_world(31.5, 31.5)

cutout = source.deepcopy()
cutout.wcs.crpix -= [12, 8]
cutout.pixel_shape = (40, 40)
assert tuple(source.wcs.crpix) == (32.5, 32.5)
assert center.separation(cutout.pixel_to_world(19.5, 23.5)).arcsec < 1e-9

print(source.wcs.crpix, cutout.wcs.crpix, center.ra.deg, center.dec.deg)
