# Additional public cosmology call sites

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

Read on 2026-12-08 through the GitHub connector at the immutable commits below.
These are source observations, not fresh executions, dependency admissions,
measured runtime shares, observed catalog sizes or usage-frequency estimates.
They do not change the ten-project engineering denominator or add speed votes.
Complete files were retrieved remotely and the cited call sites inspected;
their bytes are not archived here.

| Source | Observed work | Implication and limits |
| --- | --- | --- |
| [Synference library.py, commit 0e24fd6, lines 748–808](https://github.com/synthesizer-project/synference/blob/0e24fd636dee5d18130556628f90684d44ed9eb7/src/synference/library.py#L748-L808) | Star-formation-history grid construction draws a configurable redshift array, evaluates its cosmic ages, subtracts a scalar age at a limiting redshift, and converts the result to Myr. Planck18 is the default cosmology. A second path accepts supplied arrays (lines 1191–1210). | An actual dependent project uses vector cosmic ages. Array length and redshift range are caller-controlled; neither native eligibility nor a large default count follows. The default limiting redshift is 15, so its scalar anchor remains outside the candidate domain. Full synthesis/model generation and its other dependencies are unmeasured. |
| [GraphWeb_DESI galaxy_catalog.py, commit d42c40a, lines 29–44 and 125–141](https://github.com/jdpkololgi/GraphWeb_DESI/blob/d42c40aded94ab8ba6b75f42cd1f7b657d16b892/workflows/utilities/galaxy_catalog.py#L125-L141) | A FITS catalog passes quality, stellar-mass and target-selection predicates. The selected Z column goes through Planck18 comoving distances in Mpc, then SkyCoord and a Galactic transform. | This supplies a concrete survey-catalog distance call site. Actual rows, redshift bounds, source data identity and runtime shares have not been observed. A distance-kernel speedup would not establish the same gain for FITS reads, selection, coordinate construction and transformation. |
| [rbcodes galaxy_group_finder.py, commit d8034ac](https://github.com/rongmon/rbcodes/blob/d8034ac0c6640e07f817095406a77858d34a4433/src/rbcodes/catalog/galaxy_group_finder.py#L632-L703) | Group finding uses Planck18 by default and evaluates angular-diameter distances for individual primary redshifts inside pair loops. | Importing the same cosmology does not imply a vector call. This scalar path does not reach the new minimum-4096 strategy. Rewriting it into batched calls would be a separate algorithm change requiring its own parity and pipeline measurement. |

The official [cosmology guide](https://docs.astropy.org/en/stable/cosmology/index.html)
also documents array distance, age and lookback calculations. Moving stable
documentation currently describes Astropy 8; this library's declared oracle
remains Astropy 7.2.4. The retained version-specific
earlier call-site audit (archive file `cosmology-reach08/REPORT.md`) still governs the selected
lenstronomy workflow and the official million-element inverse/interpolation
example. That inverse example performs a small forward grid evaluation; it
must not become evidence of a million independent quadratures.

The planned 100,000 / 1,000,000 / 10,000,000 forward age/distance cases are
explicitly seeded synthetic stress cases motivated by these operations. They
are not replays of the linked projects or observed survey redshifts. A future
real-data case needs checksum-pinned inputs and the original quality/domain
policy, with I/O and selection boundaries stated separately.

The [fast-anything reference](https://github.com/EL4CTEO/fast-anything)
was also checked through its README (Git blob
`58dbb2648e0d946a85cd585f11080dadac460884`, first 135 lines). Its profiling,
recorded-call replay, reversible ports and whole-application A/A controls are
relevant engineering practices. Its example speedups and bounded call replays
provide no Astropy performance evidence or all-domain equivalence proof.
