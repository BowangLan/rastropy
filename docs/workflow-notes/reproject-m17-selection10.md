# M17 metadata progress: redirect attempt and offline selection

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

The live redirect-fragment03 attempt retained three HTTP responses: 302/200/200,
57,643 body bytes in total. The unchanged original SkyCoord resolver returned one
coordinate; the IRSA response was 56,902 bytes with an ISO-8859-1 declaration.
The existing UTF-8-only pre-parser fence refused that response before the original
VOTable parser. This is a recorded policy/domain refusal, not a service outage or
an unsuccessful name-resolution call. The owned worker exited 1 cleanly; all
recorded source, transport, environment and slot restoration checks passed.
No SIA table, FITS acquisition or full recipe was completed by this live attempt.

A separate **offline** gate then reused those exact retained IRSA bytes. Its narrow
preflight derivative additionally admits the exact ISO-8859-1 declaration,
bounded passive HTTPS documentation LINK metadata, and four explicitly named,
typed/UCD numeric vector columns with exactly two TD tokens. It does not transcode
or rewrite the raw response or replace the original PyVO/Astropy parser. The
review retains unchanged caps/allocation-estimate expression and the AST reversal
to the original preflight. Other unsupported XML/external/binary forms still
refuse. The allocation estimate is a planning fence, not an OS memory bound.

Offline parse01 failed in its **observer** on numpy.ma.MaskedArray; the parser
failure is not inferred from that report. The separate parse02 observer handles
that exact type and completed the declared subset gate: 48 rows, 32 columns,
no warnings, and eight ordered builtin-str URLs under **both** original literal
byte-cast and string predicates. The original parser was called twice on the same
retained response. Its worker asserted equality of the two typed snapshots and
warning records but persisted only **one** table snapshot. This publication
cannot independently compare two separately persisted tables.

Machine summary (archive file `summary.json`), source/origin index (archive file `source-index.json`),
byte-preserving evidence archive (archive file `evidence.tar.gz`),
builder readback (archive file `builder-verification.json`) and checksums (archive file `SHA256SUMS`) retain:

- The actual redirect-fragment03 true admission, Root admission/launch drivers,
  launch/monitor/raw failure report, response bodies and captured headers.
- Frozen fragment source (103 manifest payloads), launcher (63), source review
  and compact actual-response audit. Their original false proposals remain false;
  the independently supplied true admission is separate.
- All current offline source, rejected encoding-only/link-only lineage,
  parse01 source/observer failure, parse02 result and selection provenance,
  plus the narrow independent source/artifact review.

The current offline worker/source bytes are captured **post hoc**, with an explicit
scope in `offline-source-capture.json`. The raw parse02 report binds the body and
base/candidate preflight hashes but does not record a complete worker SHA or
historical execution argv. Execution-to-worker binding additionally relies on the
retained Root execution history. No historical command or execution log is
invented here. The three focused tests were parent-reported passing; the review
inspected them without rerunning. All test source and rejected witnesses are
retained; no absent test log is fabricated.

The observer records a bounded typed subset, including data, masks, fill state,
units, metadata and selected flags; some lazy property reads can initialize state.
It does not prove full state, storage/alias identity or absence of all observer
side effects. The direct offline parse gate had **no owned RSS monitor** and no
hard memory limit. Zero intercepted Python network entries and restored bindings
are observed; OS-wide network isolation is not proven. Reproject's version row is
distribution metadata; recorded scientific imports were NumPy, Astropy and PyVO.

No further network, FITS download, live repeated-query/six-stage completion,
mosaic, full 29-unit source trace, performance, parity or project-coverage vote is
established. The eight URLs are source-pinned future acquisition candidates only.
The newer FITS preparation is not included and has not been executed by this
publication. Installed environments, wheels and old complete archives are excluded;
exact profile/runtime pins remain. The earlier [cache-contract failure](reproject-m17-metadata09.md),
[cache fix/no-redirect policy refusal](reproject-m17-cache09.md), and
[source-only preparation](reproject-m17-preparation09.md) stay sealed
separately. This publication performed only stdlib byte/index readback, with no
scientific imports, network request or replay.
