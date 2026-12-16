# Confirmation after correcting counters

The first [public measurement](https://github.com/BowangLan/rastropy/actions/runs/49837011700)
uses `fdaba74`. A separate check turned a division warning into an
exception in `cosmicray_median`. The stock and accelerated errors agreed,
but one histogram invocation could be counted before the residual was
computed, leaving an inconsistent total. The follow-up defers the new
counters until the inner operation returns successfully. The existing
counter and the new ones now advance at the same point.
The [regression test](../../../tests/test_ccdproc_median.py) checks both
initial and previously populated counters.

Repeat all four jobs once on the corrected source using the same
[protocol](METHOD.md), inputs, earlier release, schedule and control
thresholds. Require identical recorded detector outputs and compare
the guide's 62 observations on each host. Preserve both sets of
measurements, including inconclusive comparisons and any regressions.
Use only the corrected guide for the current project assessment. Do not
pool across jobs or attribute variation between hosts to the counter fix.
The two sets of timings add no independent project votes.
