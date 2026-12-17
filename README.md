# Decimal dates from the NANOGrav 15-year timing release

The NANOGrav Collaboration, [NANOGrav 15-year pulsar timing dataset, v1.0.1](https://doi.org/10.5281/zenodo.8104459),
distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [timing data paper](https://arxiv.org/abs/2306.16217).

Rastropy extracted field three of the 76 primary narrowband TEMPO2 files in
archive and row order. This derived column preserves the printed digits and
omits comments, headers, all other fields and 260 records on UTC leap days.
It contains 829,357 newline-delimited dates compressed with gzip. No
calibration or timing correction was applied. The column is intended for a
numeric format benchmark. See [the extraction script](https://github.com/BowangLan/rastropy/blob/main/docs/benchmarks/development305/extract.py).

SHA-256 of uncompressed bytes
`95668c80889135a939a72790443e119a14c736977c304b0f47745478dd1dfb04`.
