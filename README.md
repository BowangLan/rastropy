# 2MASS M17 benchmark inputs

Eight unmodified public K-band FITS images from the [2MASS All-Sky Atlas
Image Service](https://doi.org/10.26131/IRSA121). The [Rastropy input manifest](https://github.com/BowangLan/rastropy/blob/e79ddc1ad5e4e086c12e4864f77e8b70df35096c/docs/benchmarks/development269/inputs.json)
records each original service URL, compressed byte count and SHA-256.
Run `sha256sum -c SHA256SUMS` in this checkout to verify the files.

The University of Massachusetts and IPAC at Caltech conducted the Two Micron
All Sky Survey (2MASS) with funding from NASA and NSF. These images come from
the NASA/IPAC Infrared Science Archive (IRSA), operated by Caltech under a
NASA contract. Please credit the survey and archive when using their data.

The images carry IRSA's [public data terms](https://irsa.ipac.caltech.edu/data_use_terms.html)
([CC0](https://creativecommons.org/publicdomain/zero/1.0/)).
See also [2MASS acknowledgments](https://irsa.ipac.caltech.edu/data/2MASS/docs/releases/allsky/faq.html).
This data-only branch keeps the atlas files out of the default source tree.
