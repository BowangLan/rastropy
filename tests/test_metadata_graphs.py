"""Finite differential check for every graph in the documented two-node domain."""

import copy
from itertools import product

from rastropy import _native


def edges(kind, index):
    targets = [i for i in range(6) if kind is not tuple or i != index]
    for length in range(3):
        yield from product(targets, repeat=length)


def graph(kinds, links):
    # Allocate mutable vertices first so the single possible tuple can refer to them.
    root = {}
    objects = [k() for k in kinds] + [root, b"atom", [0, -0.0, True], ("a", None)]
    for i, kind in enumerate(kinds):
        if kind is tuple:
            objects[i] = tuple(objects[j] for j in links[i])
    for i, kind in enumerate(kinds):
        children = [objects[j] for j in links[i]]
        if kind is list:
            objects[i].extend(children)
        elif kind is dict:
            objects[i].update(enumerate(children))
    root.update(first=objects[0], second=objects[1])
    return root


def compare(source):
    a, b = {}, {}
    first = copy.deepcopy(source, a)
    second = _native.metadata_copy(source, b, copy)
    assert [id(x) for x in a.pop(id(a), [])] == [id(x) for x in b.pop(id(b), [])]
    assert list(a) == list(b)
    # Construct a bijection between reference and candidate containers.
    forward = {}
    reverse = {}
    pending = [(source, first, second)]
    while pending:
        original, ref, actual = pending.pop()
        assert type(ref) is type(actual) is type(original)
        if type(original) not in (list, tuple, dict):
            assert ref is actual is original
            continue
        assert (ref is original) == (actual is original)
        if id(ref) in forward:
            assert forward[id(ref)] is actual
            continue
        assert id(actual) not in reverse
        forward[id(ref)] = actual
        reverse[id(actual)] = ref
        if type(original) is dict:
            assert list(original) == list(ref) == list(actual)
            pending.extend(zip(original.values(), ref.values(), actual.values(), strict=True))
        else:
            pending.extend(zip(original, ref, actual, strict=True))
    assert all(forward[id(a[k])] is b[k] for k in a)


def test_all_two_node_graphs():
    count = 0
    for kinds in product((list, dict, tuple), repeat=2):
        if kinds == (tuple, tuple):
            continue
        choices = [edges(kind, i) for i, kind in enumerate(kinds)]
        for links in product(*choices):
            try:
                compare(graph(kinds, links))
            except Exception as exc:
                raise AssertionError((kinds, links)) from exc
            count += 1
    assert count == 4 * 43**2 + 4 * 43 * 31 == 12_728
