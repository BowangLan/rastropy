"""Generate the two binary64 components of each base-2 scale, independently."""

import struct
from decimal import Decimal, localcontext


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def table(precision):
    with localcontext() as context:
        context.prec = precision
        rows = []
        for i in range(128):
            exact = Decimal(2) ** (Decimal(i) / 128)
            high = Decimal(float(exact))
            tail = exact / high - 1
            rows.append((bits(high) - (i << 45), bits(tail)))
        return rows


if __name__ == "__main__":
    rows = table(100)
    if rows != table(180):
        raise ArithmeticError("unstable table")
    print("// Generated with docs/benchmarks/development298/table.py.")
    for col, name in enumerate(("SCALE", "TAIL")):
        print(f"pub(super) static {name}: [i64; 128] = [")
        for row in rows:
            value = row[col]
            print("    " + str(value - 2**64 if value >= 2**63 else value) + ",")
        print("];")
