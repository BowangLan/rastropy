# Eight original M17 image inputs

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

The bounded acquisition retained all eight original selected 2MASS URLs, in
order, with eight HTTP GETs: 12,795,908 compressed wire bytes and 16,888,320
decompressed FITS bytes. Each single-layer gzip stream passed CRC and EOF
validation. Each file has a single primary 512 × 1024 image, stored as FITS
32-bit floating point. The original compressed bodies are the cache fixtures;
the decompressed companions were used for header admission.

This is input acquisition and header validation. Numeric image arrays and the
complete 29-unit mosaic recipe were not executed by this worker. The headers
identify SIN celestial projections, which require separate native support from
the existing TAN transforms. Full workflow parity and speed remain unmeasured.

The worker and parent source checks passed. The 31 owned-process samples peak
at 53,313,536 bytes; the worker exited cleanly with no remaining owned process.
Sampling provides observed resource use, not a hard memory bound.

The source index (archive file `source-index.json`), exact evidence archive (archive file `evidence.tar.gz`)
and checksums (archive file `SHA256SUMS`) retain the reviewed gzip-support source, separate
false proposal and true execution admission, raw responses and FITS companions,
launch records, monitor journal and independent actual-input audit. Earlier
gzip refusal (archive file `../reproject-m17-input10/README.md`) and
[metadata/selection evidence](reproject-m17-selection10.md) remain
separate records. No dataset member was omitted, replaced or silently retried.

Local byte verification during publication makes no new scientific, parity,
performance or project-coverage claim. The overall 100×/90% target remains unmet.
