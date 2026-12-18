"""Check the row representation argument and exercise both compiled pair parsers."""

import numpy as np

from rastropy import _native


def representation():
    # Use one distinct symbol per position. Row content is the substitution
    # of any nonzero ASCII code point for each symbol. Padding has its own
    # symbol, None. The old width is the longest string in the sequence.
    count = 0
    for width in range(1, 33):
        for size in range(1, width + 1):
            tokens = list(range(size))
            old = tokens + [None] * (width - size)
            scratch = ["stale"] * 32
            for index, token in enumerate(tokens):
                scratch[index] = token
            new = scratch[:size]
            end = old.index(None) if None in old else width
            assert all(c is None for c in old[end:])
            assert old[:end] == new == tokens
            # Membership of '.' in the first five positions is invariant
            # for every substitution, including more than one dot.
            assert set(old[:5]) - {None} == set(new[:5])
            count += 1
    print(count, "symbolic length and padding combinations")


def differential():
    # Compare the compiled APIs on all single nonzero ASCII substitutions
    # of three rows. Use both short and long neighbors in each batch.
    count = 0
    for decimal, hour, line, short in [
        (True, False, "+359.99999999999 -1.000000000001", "0.0 0.0"),
        (False, True, "J235959.99-895959.99", "J000000+000000"),
        (False, False, "359:59:59.123456 -89:59:59.9", "0:0:0 0:0:0"),
    ]:
        rows = [line, short] * 128
        assert _native.skycoord_text_rows(rows, decimal, hour) is not None
        for i in range(len(line)):
            for code in range(1, 128):
                rows[128] = line[:i] + chr(code) + line[i + 1 :]
                words = np.asarray(rows).view(np.uint32).reshape(len(rows), -1)
                old = (
                    _native.skycoord_decimal_degrees(words)
                    if decimal
                    else _native.skycoord_sexagesimal_components(words, hour)
                )
                new = _native.skycoord_text_rows(rows, decimal, hour)
                assert (old is None) == (new is None), rows[128]
                if old is not None:
                    for a, b in zip(old, new, strict=True):
                        for x, y in zip(
                            (a,) if decimal else a, (b,) if decimal else b, strict=True
                        ):
                            assert (x.dtype, x.shape, x.tobytes()) == (
                                y.dtype,
                                y.shape,
                                y.tobytes(),
                            )
                count += 1
    print(count, "empirical ASCII substitutions checked against the padded parser")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    representation()
    differential()
