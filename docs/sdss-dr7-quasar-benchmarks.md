# Observed SDSS DR7 redshift preparation

The [original SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
provides a bounded observed input for forward cosmology operations. Its
[catalog paper](https://arxiv.org/abs/1004.1167v1) and the pinned
[AstroML loader](https://github.com/astroML/astroML/blob/d7485a8acd8d01d927fc381e3a58653e6cd47865/astroML/datasets/dr7_quasar.py)
define the provenance. This is a new named analysis on observed redshifts, not
a replay of AstroML, GraphWeb_DESI or Synference and not an additional vote in
the ten-project engineering mix.

One bounded HTTPS GET obtained the original ASCII gzip from
[SDSS](https://das.sdss.org/va/qsocat/dr7qso.dat.gz). Its 13,439,196 compressed
bytes have locally observed SHA256
`7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db`.
This digest was computed after acquisition; no publisher SHA256 was assumed.
Streaming gzip validation checked CRC/ISIZE and EOF. The decoded 51,947,227 bytes
have SHA256 `bb5744092e21af5a06ee9b7bfec82b08b17487ebe0e7ac1f464f603cb53b551f`.
The compressed input is retained locally under `benchmark-results/inputs/`;
large data bodies are not embedded in source/evidence archives.

The offline [preparation command](../benchmarks/prepare_sdss_dr7.py) skips the
same 80 header lines and extracts zero-based column 3 into float32. A separate
NumPy tokenizer/converter checks every output bit against the streaming parser.
Actual results are:

| Input property | Observed value |
| --- | ---: |
| Original rows | 105,783 |
| Nonfinite / negative redshifts | 0 / 0 |
| Redshifts above 4 | 1,248 |
| Explicitly selected `0 <= z <= 4` rows | 104,535 |
| Minimum, original float32 precision | 0.06449999660253525 |
| Maximum, original float32 precision | 5.4608001708984375 |
| Median, original float32 precision | 1.4937000274658203 |

The full original array and order are preserved. Selection produces separate
arrays and original uint64 row indices. It is an adaptation and must never be
presented as the untouched catalog. The recorded 0.10.0 whole-array guard sent
the original array to Astropy because it contains redshifts above 4; the selected
input was eligible for the realization accelerator.

The separate 0.10.0 public-call correctness gate executed both inputs through
`Planck18.age` and `Planck18.comoving_distance` in reference A1, repeated reference
A2 and Rastropy roles. All twelve outputs are retained. Repeated references and
both original-catalog fallback outputs matched bitwise. Selected native results
passed `rtol=2e-11, atol=2e-8` in the output unit, plus class, unit, shape, dtype,
storage flags, warning, input and selected-state checks. The largest selected
age/distance absolute differences were approximately `1.07e-14 Gyr` and
`1.18e-11 Mpc`. Raw model lazy-cache changes remain recorded without normalization.
An independent reader decoded all twelve outputs and verified 841,272 non-A1
comparisons, including the original/selection linkage. The [closed evidence
bundle](benchmarks/sdss-dr7qso52/README.md) retains this readback and the raw
records; its 113 stored members also passed a separate parent integrity and
origin check. Full hidden-state equivalence is unproved. No observed-catalog
throughput claim follows from this correctness gate.

To reproduce extraction from the checksum-pinned local input into a fresh directory:

```sh
uv run --offline --locked --no-sync python -m benchmarks.prepare_sdss_dr7 \
  --input benchmark-results/inputs/sdss-dr7qso.dat.gz \
  --sha256 7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db \
  --output benchmark-results/sdss-dr7qso-prepared
```

Preparation performs no network access or performance measurement. It bounds
compressed/decoded bytes, line length and row count, rejects changed files and
refuses an existing output directory. The NPY files and result JSON retain
hashes, dtypes, selection policy and extraction provenance. Replicating or
resampling these rows to make large/super inputs would be synthetic derivatives,
not additional observed objects.

SDSS data terms are separate from the AstroML software license. Follow the
[SDSS acknowledgment and use terms](https://classic.sdss.org/collaboration/credits.php)
and cite the catalog paper; no dataset relicensing or redistribution grant is
inferred from a software license. These quasars do not establish astronomer
usage frequencies or a population-weighted 90% coverage claim.

## Full-row input for inverse validation

The working tree can prepare a small derived FITS containing every original
redshift, in original order and at the original float32 precision:

```sh
uv run --offline --locked --no-sync python -m benchmarks.prepare_inverse_catalog \
  --input benchmark-results/inputs/sdss-dr7qso.dat.gz \
  --output benchmark-results/sdss-inverse-catalog
```

This is a derived extraction, not the originally published FITS catalog.
Preparation verifies the pinned compressed and decoded hashes, compares all
rows with an independent NumPy tokenizer, writes FITS checksums, and verifies
every float32 bit after the FITS round trip. Its sidecar records source and
derived-file hashes, dtype, row count and the absence of selection/replication.

Public inverse benchmark cases accept this file through `--catalog-fits`.
Planck18 forward quantities are derived from every observed redshift outside
the inverse-call clock. The redshifts are observations; the resulting inverse
targets are computed quantities. The `*_original_*` cases pass the same exact
Astropy bound method to both inverse APIs:
`cosmology_inverse_brent_original_luminosity` and
`cosmology_inverse_brent_original_age`. No tier or row-count override trims or
replicates an observed catalog.

For full-output correctness validation without a timing claim, use
`--gate-only --allow-expensive --parity-artifacts-dir <fresh-directory>` with
the runner. It saves both numerical outputs and returns `validated` without
warmups, timing samples or speedup fields. A complete original scalar baseline
can still take substantial time. The independently readable values do not
prove all live storage, hardware floating-status or hidden-state equivalence.

An earlier development196 full-row luminosity-distance gate timed out after entering
the paired correctness gate. The journal cannot identify which enclosed call
was active at interruption. It did not produce a completed paired gate or
a qualified performance result. The retained journal stops at `gate_start`;
the timeout is not superseded by candidate-only diagnostics or a different
reference procedure.

A separate correctness-only luminosity-distance adaptation completed: it
grouped inverse targets by their exact float64 bit patterns, ran the literal
public Astropy scalar solve for each of 30,885 distinct targets, then expanded
those answers back to all 105,783 original rows. An independent reader verified
the exact-bit map, original row order and every expanded-row comparison. The
maximum absolute difference from the candidate was approximately
`3.497202527569243e-13` in redshift, within the declared
`2e-10 + 2e-8*abs(reference)` budget. No scalar-reference or candidate warnings
were recorded, and no performance was measured.

This adaptation assumes unchanged pure canonical forward methods, identical
units and solver arguments, and no warning, callback or concurrent side effects.
It changes solve order, repeated calls and cache activity; it does not reproduce
full-call storage or hidden state. Its numerical result does not establish
unadapted full-call parity, observed-catalog throughput, or benchmark
qualification, and does not supersede the earlier timeout.

A separate unadapted public-call correctness gate completed on the updated
scalar-excursion implementation using all 105,783 original rows. It returned
`validated`. Independent readback checked every full-array reference/candidate
pair against `2e-10 + 2e-8*abs(reference)` and found a maximum absolute
difference of `3.497202527569243e-13` in redshift. The complete Astropy output
also matched the expanded adapted reference bitwise on every row. No warnings,
warmups or timing events were recorded, and no performance was measured.

This completed full-call result is separate from the unique-target adaptation
and the historical timeout; each retains its own source identity. It establishes
the declared observed-catalog correctness gate for this luminosity-distance
case, with the storage and hidden-state limits above. It does not qualify
observed-catalog throughput or a population-coverage claim. The
[development196 report](benchmarks/development196/REPORT.md) records the
procedures, retained outputs and independent audits.
