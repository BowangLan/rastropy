"""Record the header before and after lazy reads, edits, copy and serialization."""

import io
import warnings
from hashlib import sha256

from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical


def scalar(x):
    if type(x) is float:
        return "float", x.hex()
    if type(x) is complex:
        return "complex", x.real.hex(), x.imag.hex()
    return type(x).__name__, x


def snapshot(h):
    require(type(h) is fits.Header and type(h._cards) is list, "exact header and list")
    require(all(type(c) is fits.Card for c in h._cards), "exact cards")
    require(len({id(c) for c in h._cards}) == len(h._cards), "aliased card")
    indices = []
    for ind in (h._keyword_indices, h._rvkc_indices):
        require(ind.default_factory is list, "factory")
        indices.append((type(ind).__name__, [(k, list(v)) for k, v in ind.items()]))
    return (
        tuple(vars(h)),
        h._modified,
        indices,
        [tuple((k, scalar(v)) for k, v in vars(c).items()) for c in h._cards],
    )


def state_digest(h):
    return sha256(canonical(snapshot(h))).hexdigest()


def disjoint(h, k):
    def mutable(o):
        yield id(o)
        yield id(vars(o))
        yield id(o._cards)
        for index in (o._keyword_indices, o._rvkc_indices):
            yield id(index)
            yield from map(id, index.values())
        for c in o._cards:
            yield id(c)
            yield id(vars(c))

    require(set(mutable(h)).isdisjoint(mutable(k)), "shared mutable state")


def transition(h):
    """Mutate a header but leave a saved copy untouched. Check resulting FITS bytes."""
    start = state_digest(h)
    read = [(c.keyword, scalar(c.value), c.comment) for c in h.cards]
    accessed = state_digest(h)
    pre = h.tostring().encode("ascii")
    copy = h.copy()
    disjoint(copy, h)
    h.set("RTEST1", -0.0, "signed zero")
    h.insert("RTEST1", ("RTEST2", True))
    h.add_history("local test")
    h.add_comment("local edit")
    h["RTEST1"] = 1.25
    h.comments["RTEST1"] = "replaced"
    h.append(("RTEST2", 42, "duplicate"))
    h["RTEST2", 1] = 7
    del h["RTEST2", 0]
    require(h["RTEST2"] == 7 and h["RTEST1"] == 1.25, "edit")
    after = state_digest(h)
    out = io.BytesIO()
    h.tofile(out)
    post = out.getvalue()
    require(pre == copy.tostring().encode("ascii") and post != pre, "ownership")
    returned = fits.Header.fromstring(post)
    require(returned.tostring().encode("ascii") == post, "round trip")
    return (
        start,
        read,
        accessed,
        pre,
        after,
        post,
        state_digest(h),
        state_digest(returned),
        state_digest(copy),
    )


def capture(fn):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            obj = fn()
        except Exception as exc:
            result = "error", type(exc), exc.args, str(exc)
        else:
            result = "ok", obj
        return result, tuple((event.category, str(event.message)) for event in notes)
