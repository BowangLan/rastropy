"""Enumerate every ordered four-node diagram in a small cache grammar."""

import copy
import itertools

from astropy.coordinates import ICRS

from rastropy import _wcs_components as impl


def choices(n):
    yield "atom", ()
    for kind in ("list", "dict", "tuple"):
        for arity in (1, 2):
            for edges in itertools.product(range(n), repeat=arity):
                yield kind, edges


def graph(description):
    nodes = []
    for i, (kind, indices) in enumerate(description):
        children = [nodes[j] for j in indices]
        if kind == "atom":
            node = f"source-{i}"
        elif kind == "list":
            node = children
        elif kind == "dict":
            node = dict(zip("ab", children))
        else:
            node = tuple(children)
        nodes.append(node)
    return nodes


def check(description, frame):
    # Keep all nodes reachable, even if a later node omits an earlier one.
    nodes = graph(description)
    cache = (frame, nodes)
    ref, memo = {}, {}
    ref[id(ref)] = []
    memo[id(memo)] = []
    expected = copy.deepcopy(cache, ref)
    actual, cls = impl._KERNEL(cache, memo, impl._KINDS)
    assert cls is ICRS and actual is not cache and actual[0] is not frame
    assert actual[1] is memo[id(nodes)]
    assert [k if k != id(ref) else None for k in ref] == [
        k if k != id(memo) else None for k in memo
    ]
    assert list(map(id, ref[id(ref)])) == list(map(id, memo[id(memo)]))
    for i, (_, edges) in enumerate(description):
        x, y, z = nodes[i], expected[1][i], actual[1][i]
        assert type(x) is type(y) is type(z)
        assert (y is x) == (z is x)
        assert z is memo.get(id(x), x)
        if type(x) is str:
            continue
        if type(x) is dict:
            assert list(x) == list(y) == list(z)
            children = z.values()
        else:
            children = z
        assert all(v is actual[1][j] for v, j in zip(children, edges, strict=True))
    assert len({id(node) for node in actual[1]}) == len(nodes)


def main():
    if not __debug__ or not impl._intact() or not impl.bridge._enabled():
        raise RuntimeError("Use assertions and the pinned native profile")
    frame = ICRS()
    # Fix the surrounding frame so enumeration varies the graph alone.
    frame.representation_info.clear()
    count = 0
    for diagram in itertools.product(*(choices(n) for n in range(4))):
        check(diagram, frame)
        count += 1
    assert count == 1 * 7 * 19 * 37
    print(f"Verified all {count:,} ordered four-node diagrams.")


if __name__ == "__main__":
    main()
