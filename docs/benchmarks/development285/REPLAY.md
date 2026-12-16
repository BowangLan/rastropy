# Confirming the frame representation guard

Run the [original protocol](METHOD.md) once per tier on the corrected
build, preserving the timing driver, original comparison build, data,
observer, independent control, order, warmups, rounds and interpretation.
The change under test restricts admission when a caller edits an Astropy
frame after obtaining it from the WCS. Exercise those edits in unit
tests. The guide retains ordinary frame settings throughout.

Compare all measured outputs, including the direct mapping representation,
with the archived first run. Check scheduling, cache usage, exits and
the full set of timings. Report every tier separately, including any
unstable controls. Retain the initial results independently. Do not pool
across jobs or count the confirmation as another project.
