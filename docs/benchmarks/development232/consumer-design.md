# Supplementary Fermi comparisons

After measuring SDSS and ZTF and observing the Gammapy and Unicode routes,
measure a distinct catalog. Use one fresh pinned process with the previous
study's additional packages. No concurrent test suite. First time unmodified
Gammapy 2.2 SourceCatalog4FGL construction and positions. Then time direct
Table.read on the point source HDU with default byte handling. Finally time
the same call with character_as_bytes=False. All three use the original
Astropy imports and a scope around the call for the accelerated role.
Use the previous balanced six rounds, warmups, A/A check, paired intervals,
thresholds and clocks. Retain the three full warmups and all 18 measured
calls for each. Check all main table columns on every observation. For
Gammapy also check position bytes. Record dispatch on warmups.
This post hoc study measures potential overhead when decoding is bypassed
and the effect of explicit Unicode on a wide real file. Keep its results
separate from the original nine and from project qualification.
