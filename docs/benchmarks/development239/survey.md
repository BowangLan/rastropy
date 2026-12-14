# Stacking whole light curves and the full ZTF DR24 shard

Use the [original DR24 shard](../../../benchmarks/ztf.py) with PyArrow
23.0.0 in 1,024-object batches. Prepare a separate table for each of
the first 1,024 and 8,192 objects in two cases. For the full file,
prepare one table per batch. Combine in input order with exact schema
matching. Include every observation and preserve object ID, heliocentric
MJD, magnitude, magnitude error and flags. Keep all 18,700,759 rows
in the largest run, including observations that a later quality cut
may reject. Column payload in that case is 523,621,252 bytes.

Use the same six balanced orders, three roles, warmups, control,
CPU, thread counts, bootstrap and decision rules as the
[Fermi design](design.md). Only measure the public stack and its scope.
Preparation and validation are outside the timer. Validate all
result bytes against incremental hashes of the original buffers
in their input order. Check source hashes again, units, shape, dtype,
storage independence, parent links, warnings, keys and layout.
Both implementations are imported in this additional study.
Check the actual Rust dispatch for each candidate warmup.
Do not pool with Fermi or count these as additional project votes.
