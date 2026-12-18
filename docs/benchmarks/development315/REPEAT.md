# Why repeat the measurements?

The [first build](https://github.com/BowangLan/rastropy/commit/65d3b5228bea7bc44cf870342a30b6dab8baf0e6)
ran all sizes in [three hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50217834698).
All stock controls met the declared stability rule. The largest run
beat stock by a factor of 2.09 but took longer than specialized NumPy.

The first packing loop checked the mask and divided the linear index
by the row width at every pixel. The revised implementation processes
whole rows. If the previous mask was clear and no mask is supplied,
check every exponent before converting any sample. A separate pass
converts the data to complex128. The remaining general path checks
each invalid flag. If the interpolation weight test selects no
cells, skip the empty assignment. Also check floating-point controls
on every visit and invalidate retained callbacks in copied contexts.

Repeat **all three sizes** with the [same protocol](METHOD.md), worker,
controls, order, seed and decision rules. Keep the first records in
[initial](initial/) and analyze the two campaigns separately. The
second campaign measures the revised public build. Different hosts
and process placement prevent attributing a timing change between
campaigns to these edits alone. No individual visit is reused.
