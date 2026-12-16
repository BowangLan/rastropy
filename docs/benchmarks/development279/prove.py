"""Integer layout, slicing and buffer span lemmas for the coordinate workers."""

import z3 as z


def prove(name, premises, claim):
    solver = z.Solver()
    solver.set(timeout=15000)
    solver.add(*premises)
    if solver.check() != z.sat:
        raise AssertionError(f"{name} has no checked witness")
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError(f"unknown or false: {name}")
    print(name, "proved")


def layout():
    # One row-major step suffices by induction from the innermost dimension.
    outer, inner, i, j, a, b, stride = z.Ints("outer inner i j a b stride")
    dims = [outer >= 1, inner >= 2, 0 <= i, i < outer, 0 <= j, j < inner]
    idx = i * inner + j
    prove("Valid row index", dims, z.And(0 <= idx, idx < outer * inner))
    prove(
        "Unique row for each pair",
        [*dims, 0 <= b, b < inner, a * inner + b == idx],
        z.And(a == i, b == j),
    )
    prove(
        "Flat borrow preserves byte offset",
        [*dims, z.Or(stride == 8, stride == 24)],
        idx * stride == i * (stride * inner) + j * stride,
    )
    prove("Contiguous transition", dims, i * inner + (inner - 1) + 1 == (i + 1) * inner)
    n, k = z.Ints("n k")
    bounds = [n >= 1, n <= 2**26, i >= 0, i < n, 0 <= k, k < 3]
    prove(
        "Packed addresses fit the byte span",
        bounds,
        z.And(8 * (3 * i + k) == 24 * i + 8 * k, 24 * i + 8 * k + 8 <= n * 24, n * 24 < 2**31),
    )
    prove(
        "All component reads are covered by the span",
        [*bounds, z.Or(stride == 8, stride == 24)],
        z.And(i * stride + 8 <= (n - 1) * stride + 8, (n - 1) * stride + 8 <= n * 24),
    )


def chunks():
    n, k, i, j, a, stride = z.Ints("n k i j a stride")
    # k is one in the serial path. Otherwise it is the worker cap after
    # limiting by available parallelism and n // 65536.
    common = [1 <= n, n <= 2**26, 1 <= k, k <= 8, z.Or(k == 1, n >= k * 65536)]
    width = z.Int("width")
    plan = [*common, (width - 1) * k < n, n <= width * k]
    prove(
        "Nonempty tail and at most seven children",
        plan,
        z.And(width >= 1, width <= n, (k - 1) * width < n, k - 1 <= 7),
    )
    length = z.If(i == k - 1, n - i * width, width)
    point = [*plan, 0 <= i, i < k, 0 <= j, j < length]
    prove(
        "Every worker access is in bounds",
        point,
        z.And(0 <= i * width + j, i * width + j < n, i * width < n),
    )
    prove(
        "Different worker cannot write the same row",
        [*point, i < a, a < k],
        i * width + j < a * width,
    )
    prove(
        "Local and flat offsets agree",
        [*point, z.Or(stride == 1, stride == 3)],
        (i * width + j) * stride == i * (width * stride) + j * stride,
    )
    # Every integer row has a Euclidean quotient i and remainder j. Check
    # that the selected quotient lies in the legal worker range.
    prove(
        "No missing rows",
        [*plan, 0 <= a, a < n, a == i * width + j, 0 <= j, j < width],
        z.And(0 <= i, i < k, j < length),
    )
    start, stop, base, end, p, q = z.Ints("start stop base end p q")
    prove(
        "Separate byte spans cannot alias",
        [start <= p, p < stop, base <= q, q < end, z.Or(stop <= base, end <= start)],
        p != q,
    )


if __name__ == "__main__":
    layout()
    chunks()
