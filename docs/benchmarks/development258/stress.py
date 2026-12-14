"""Finite differential checks for all binary keys through length six and mixed indices."""

import hashlib
import itertools
import json
import warnings
from collections import Counter

import astropy
import numpy as np
from astropy.table import Table

from rastropy import accelerate_index_lookup, capture_dispatch


def cases():
    for n in range(1, 7):
        for bits in itertools.product([0, 1], repeat=n):
            keys = np.asarray(bits, dtype="i8")
            q = np.resize(keys[::-1], 32 + n)
            yield "binary", {"k": keys}, q, True
    rng = np.random.default_rng(258)
    for width in (1, 2, 3, 4):
        for draw in range(96):
            n = int(rng.integers(17, 1025))
            m = 32 + draw
            keys = {}
            for i in range(width):
                dtype = np.dtype(
                    rng.choice(["i1", "u1", "<i2", ">i2", "<u4", ">i4", "<u8", ">u8", "i8"])
                )
                bounds = np.iinfo(dtype)
                vals = np.asarray(
                    [bounds.min, bounds.min + 1, 2, 3, 4, 5, 6, 7, bounds.max - 1, bounds.max],
                    dtype=dtype,
                )
                keys[f"k{i}"] = vals[rng.integers(0, len(vals), n)].astype(dtype)
            which = rng.integers(n, size=m)
            if width == 1:
                req = keys["k0"][which][::-1]
            else:
                req = [tuple(v[j] for v in keys.values()) for j in which]
            ok = (draw % 3) != 0
            if not ok:
                pos = draw % m
                if width == 1:
                    req[pos] = 13
                else:
                    req[pos] = (*req[pos][:-1], keys[f"k{width - 1}"].dtype.type(13))
            yield f"width{width}", keys, req, ok


def observe(t, request):
    engine = t.indices[0].index.data
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            out = t.loc_indices[request]
        except KeyError as error:
            result = ["miss", error.args]
        else:
            assert type(out) is list and all(type(i) is np.int64 for i in out)
            result = ["hit", len(out), hashlib.sha256(np.asarray(out)).hexdigest()]
    state = [
        (col.dtype.str, tuple(sorted(vars(col))), hashlib.sha256(col).hexdigest())
        for col in [*engine.cols, engine.row_index]
    ]
    return result, state, [(w.category.__name__, str(w.message)) for w in seen]


def main():
    counts = Counter()
    digest = hashlib.sha256()
    labels = 0
    for case, keys, request, ok in cases():
        a, c = Table(keys), Table(keys)
        for t in [a, c]:
            t.add_index(list(keys))
        ref = observe(a, request)
        with accelerate_index_lookup(), capture_dispatch() as dispatch:
            got = observe(c, request)
        assert got == ref and (ref[0][0] == "hit") == ok
        assert dispatch["table.index_lookup", "rust", str(len(keys))] == int(ok)
        if ok:
            labels += ref[0][1]
        counts[case + "_" + ref[0][0]] += 1
        digest.update(json.dumps(ref).encode())
    print(
        json.dumps(
            dict(
                astropy=astropy.__version__,
                numpy=np.__version__,
                counts=counts,
                cases=sum(counts.values()),
                matched_labels=labels,
                events_sha256=digest.hexdigest(),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
