"""Check symbolic layout and deletion arithmetic against an independent model."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def main():
    body, coeff, orders, ends = z.Ints("body coeff orders ends")
    domain = [
        4 <= body,
        body < 4096,
        0 <= coeff,
        0 <= orders,
        coeff + orders <= body - 4,
        z.Or(ends == 1, ends == 2),
    ]
    kept = body - coeff - orders
    logical = 80 * (kept + ends)
    rust = ((logical + 2879) / 2880) * 2880 - 80 * ends
    pad = (-kept - ends) % 36
    prove(
        "padding before deleting one or two complete END cards",
        domain,
        z.And(
            rust == (kept + pad) * 80,
            80 * kept <= rust,
            rust < 80 * (kept + 36),
            (rust + 80 * ends) % 2880 == 0,
            rust < 2**31,
        ),
    )
    probe = 80 * (body - coeff + ends - 1) + 3
    prove(
        "probe preserves order cards and strips the last END padding",
        domain,
        z.And(probe % 80 == 3, probe / 80 == kept + orders + ends - 1, probe <= 4096 * 80 + 3),
    )
    # p, q are retained card indices. dp and dq denote the number of dropped
    # indices below each. At most q-p-1 intervening cards can be deleted.
    p, q, dp, dq = z.Ints("p q dp dq")
    prove(
        "ordered compaction without collisions",
        [*domain, 0 <= p, p < q, q < body, 0 <= dp, dp <= p, dp <= dq, dq - dp <= q - p - 1],
        z.And(0 <= p - dp, p - dp < q - dq, q - dq < body),
    )
    i, j, u, v = z.Ints("i j u v")
    for m in range(2, 10):
        n = m + 1
        a, b = n * i + j, n * u + v
        prove(
            f"order {m} triangle, array bounds and unique cell",
            [i >= 0, j >= 0, i + j <= m, u >= 0, v >= 0, u + v <= m],
            z.And(
                i < n,
                j < n,
                j < m - i + 1,
                0 <= a,
                a < n * n,
                n * n <= 100,
                (a == b) == z.And(i == u, j == v),
            ),
        )


if __name__ == "__main__":
    main()
