"""Check the reference comparison networks on every binary pattern for each window."""

import hashlib
import re
from itertools import product
from pathlib import Path

import astroscrappy as ac
import numpy as np

from rastropy import _native

SOURCE = "99aa86fe207bd0bf6352d588ba70111d3b576adbc49a9f3f3af5fcedbe40c11c"


def network(src, side):
    # Restrict the parsed body to the expected compare-exchange language.
    body = src.split(f"PyOptMed{side}(float* p)\n{{", 1)[1].split("}", 1)[0].strip().splitlines()
    assert body.pop().strip() == f"return p[{side // 2}];"
    wires = []
    for line in body:
        m = re.fullmatch(r"PIX_SORT\(p\[(\d)\], p\[(\d)\]\);", line.strip())
        assert m
        i, j = map(int, m.groups())
        assert i != j and max(i, j) < side
        wires.append((i, j))
    return wires


def verify():
    source = Path(ac.utils.median_utils.__file__).with_name("medutils.c").read_bytes()
    assert ac.__version__ == "1.3.0" and hashlib.sha256(source).hexdigest() == SOURCE
    src = source.decode("ascii")
    assert "#define PIX_SORT(a,b) { if (a>b) PIX_SWAP(a,b); }" in src
    assert "#define PIX_SWAP(a,b) { float temp=a; a=b; b=temp; }" in src
    count = 0
    for side in (3, 5, 7, 9):
        wires = network(src, side)
        r = side // 2
        oracle = getattr(ac, f"sepmedfilt{side}")
        for bits in product((0, 1), repeat=side):
            expected = int(sum(bits) > r)
            values = list(bits)
            for i, j in wires:
                if values[i] > values[j]:
                    values[i], values[j] = values[j], values[i]
            assert values[r] == expected
            horizontal = np.tile(np.array(bits, dtype=np.float32), (side, 1))
            for plane in (horizontal, horizontal.T.copy()):
                answer = plane.copy()
                answer[r, r] = expected
                for actual in (oracle(plane), _native.separable_median(plane, side)):
                    assert actual.tobytes() == answer.tobytes()
            count += 1
    print(count, "binary inputs per network family, both directions checked on compiled filters")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    verify()
