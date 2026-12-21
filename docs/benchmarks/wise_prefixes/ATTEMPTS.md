# Execution history

## First setup stopped before collecting data

The [first attempt](https://github.com/BowangLan/rastropy/actions/runs/50854299715/job/156959104012)
at [`834fd0d`](https://github.com/BowangLan/rastropy/tree/834fd0d8d26092e091965b28fe66d93234434207)
stopped at `check_head` with `ValueError: same public wheel`. This check
runs **before** opening the journal and launching the first worker.
There were no scored visits, warm-ups or reference answers to retain.
The subsequent inventory and upload steps failed because the study
directory was empty.

The wheel checksum check and doctor probes succeeded. The log records
the same native SHA-256 as the earlier study. The first check compared
the whole `build_info()` report against that earlier host. This was
too restrictive. The installed extension reports
[the current CPU's vector width](https://github.com/BowangLan/rastropy/blob/c4cadf29df8933ca400925d7597bca636fa50e4f/rust/src/jackknife/lanes.rs#L7-L17)
for an unrelated jackknife calculation alongside its compile-time
settings. Identical binaries can return 1, 4 or 8. The previous
machine reported 4. The first failed job did not print the individual
fields, so we cannot identify the differing value from that log alone.

## Correction before measuring

Compare the wheel, native extension, installed file count and every
fixed field exactly across machines. Require a valid integer vector
width and the same width on all workers that use Rust on a given
machine. Print the CPU and full package record before validation.
Only collect an incomplete journal if one exists. The
[tests](../../../tests/test_wise_prefix_study.py) cover all three
widths and reject mutations in every fixed build field.

The [design](METHOD.md), prior Astropy journal, workload, wheel,
worker, seed, controls and reporting thresholds are unchanged.
The replacement job starts at the first reference check. This
correction replaces no timing data.
