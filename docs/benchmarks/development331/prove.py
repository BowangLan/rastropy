"""Check integer indexing obligations for incremental L.A.Cosmic passes."""

import re
from pathlib import Path

from z3 import And, If, Ints, Not, Or, Solver, sat, unsat

ROOT = Path(__file__).resolve().parents[3]


def check(name, domain, failure, expected=unsat):
    solver = Solver()
    solver.add(*domain)
    if solver.check() != sat:
        raise AssertionError(f"empty domain for {name}")
    solver.add(failure)
    if solver.check() != expected:
        raise AssertionError(name)
    print(name, expected)


def smaller(a, b):
    return If(a < b, a, b)


def larger(a, b):
    return If(a > b, a, b)


def axis(cell, halo, radius):
    # One dimension suffices since every enclosure and clip is Cartesian.
    length, start, end, hit, repaired, output, k = Ints("length start end hit repaired output k")
    image = [9 <= length, length <= 16_777_216]
    interval = [*image, 0 <= start, start <= hit, hit < end, end <= length]
    affected = [
        *interval,
        0 <= repaired,
        repaired < length,
        hit - 2 <= repaired,
        repaired <= hit + 2,
        0 <= output,
        output < length,
        repaired - halo <= output,
        output <= repaired + halo,
    ]
    left = larger(0, start - radius)
    right = smaller(length, end + radius)
    owner = output / cell
    first = left / cell
    stop = (right + cell - 1) / cell
    lo = larger(left, owner * cell)
    hi = smaller(right, (owner + 1) * cell)
    check(
        f"{cell} coverage after repair and detection",
        affected,
        Not(And(first <= owner, owner < stop, lo <= output, output < hi)),
    )
    check(
        f"{cell} unique owner",
        [*affected, k * cell <= output, output < (k + 1) * cell],
        k != owner,
    )
    # Each occupied interval fits its cell. Merging it with another
    # occupied interval retains both, and cannot reach the adjacent cell.
    a, b = Ints("old_start old_end")
    merged_lo = smaller(a, lo)
    merged_hi = larger(b, hi)
    check(
        f"{cell} enclosure",
        [*affected, owner * cell <= a, a < b, b <= (owner + 1) * cell, b <= length],
        Or(
            merged_lo < owner * cell,
            merged_lo > lo,
            merged_lo > a,
            merged_hi > (owner + 1) * cell,
            merged_hi > length,
            merged_hi < hi,
            merged_hi < b,
        ),
    )
    check(
        f"{cell} halo fits the widest filter",
        interval,
        smaller(length, end + halo) - larger(0, start - halo) < 9,
    )
    # Negative control on the geometry. A one-pixel narrower margin
    # loses a dependency allowed by these radii.
    check(
        f"{cell} reduced margin has a geometric counterexample",
        affected,
        Or(output < start - radius + 1, output >= end + radius - 1),
        sat,
    )


def main():
    code = (ROOT / "rust/src/lacosmic.rs").read_text()
    sizes = dict(re.findall(r"const (HALO|CELL_W|CELL_H): usize = (\d+);", code))
    if sizes != {"HALO": "8", "CELL_W": "128", "CELL_H": "48"} or (
        "const REVISIT: usize = 2 + HALO;" not in code
    ):
        raise AssertionError("review the radii and grid")
    halo = int(sizes["HALO"])
    for key in ("CELL_W", "CELL_H"):
        axis(int(sizes[key]), halo, halo + 2)


if __name__ == "__main__":
    main()
