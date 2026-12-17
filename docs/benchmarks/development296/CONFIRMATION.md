# Independent hosted run of the detector tasks

Two local comparisons on one and eight exposures had unstable stock
controls. The local run is continuing through the other three tasks.
Both the full local series and the original hosted aperture timing
remain in the record.

Run the unchanged [measurement script](measure.sh) once on a fresh
[GitHub runner](../../../.github/workflows/palomar-previews.yml).
Rebuild from the same package sources and lock, use the same
[protocol](METHOD.md), and verify every input against the same
[manifest](frames.json). Keep all six tasks on one CPU of that runner.
After timing, independently reconstruct the limits and decoded contact
sheets using [full sorting](independent.py).

Report each result separately, including unstable controls and any
failures. Apply the same per-row criteria for descriptive comparisons.
Do not pool hosts or substitute this run for an earlier result. This
is a follow-up prompted by local timing noise. The first hosted guide
keeps its original project weight. No confirmation task receives a vote.
