"""SMT obligations for the shared one-parameter covariance state transition."""

from z3 import (
    Array,
    BitVec,
    BitVecSort,
    Bool,
    Function,
    If,
    Int,
    IntSort,
    Or,
    Real,
    Select,
    Solver,
    Store,
    sat,
    unsat,
)


def prove(name, assumptions, differs):
    solver = Solver()
    solver.add(*assumptions)
    assert solver.check() == sat, name
    solver.add(differs)
    if solver.check() != unsat:
        raise AssertionError(name)
    print("Proved", name)


def main():
    # After the first insertion, one more identical model leaves the table invariant.
    key = Int("key")
    models = Array("models", IntSort(), IntSort())
    first = Store(models, key, key)
    prove("repeated model insertion", [], Store(first, key, key) != first)

    # The bounds here are real arithmetic, independent of rounding and library behavior.
    error = Real("error")
    bound = 10**100
    prove("real variance bound", [error >= -bound, error <= bound], error**2 > 10**200)

    # A matrix is represented by one location in a heap of 64-bit patterns.
    # Choice of array identifiers is arbitrary up to renaming the two fresh arrays.
    word = BitVecSort(64)
    heap = Array("heap", IntSort(), word)
    p, sky, spec, new_sky, new_spec = range(5)
    old_error = BitVec("old_error", 64)
    square = Function("square", word, word)
    sqrt = Function("sqrt", word, word)
    variance = square(old_error)

    def set_block(h, addr, value, label):
        # The row and column clear cover the same sole element.
        cleared = If(Bool(label), h, Store(Store(h, addr, 0), addr, 0))
        return Store(cleared, addr, value)

    # The stack getter refreshes the spectral matrix and propagates it to the sky.
    # Assigning the new sky covariance reads the spectral covariance a second time.
    ref = set_block(heap, spec, variance, "spectral_close")
    ref = set_block(ref, sky, Select(ref, spec), "sky_close")
    ref = Store(ref, new_sky, Select(ref, p))
    ref = set_block(ref, spec, variance, "second_close")
    ref = Store(ref, new_spec, Select(ref, new_sky))
    ref_error = sqrt(Select(ref, new_spec))

    parent = Select(heap, p)
    fast = Store(Store(heap, spec, variance), sky, variance)
    fast = Store(Store(fast, new_sky, parent), new_spec, parent)
    prove(
        "old and new array contents, untouched parent and final error",
        [],
        Or(ref != fast, ref_error != sqrt(parent), Select(fast, p) != parent),
    )
    # Negative control. Replacing the child without refreshing the old buffer differs.
    bad = Store(fast, sky, Select(heap, sky))
    solver = Solver()
    solver.add(bad != ref)
    assert solver.check() == sat
    print("Found a counterexample to omitting the old sky write")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
