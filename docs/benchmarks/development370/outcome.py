"""Actions return editable Astropy headers or the complete selected inventory."""

from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development370.inputs import CASES
from examples.fits_exposure_inventory import catalog_schemas, cos_inventory, header_pairs


def action(task, paths, once):
    fn = header_pairs if task in CASES else {"cos": cos_inventory, "schema": catalog_schemas}[task]
    return fn(paths, open_once=once)


def inspect_header(h):
    require(type(h) is fits.Header and not h._modified, "header")
    require(not h._rvkc_indices and h._keyword_indices.default_factory is list, "index")
    cards = h._cards
    images = []
    parsed = []
    idx = {}
    for i, c in enumerate(cards):
        require(type(c) is fits.Card and c._verified is c._modified is False, "state")
        images.append([c._keyword, c._image])
        idx.setdefault(c._keyword, []).append(i)
        if c._value is not None or c._valuestring is not None:
            parsed.append([c._keyword, c._value, c._valuestring])
    require(list(h._keyword_indices.items()) == list(idx.items()), "positions")
    return dict(cards=len(cards), raw=digest(canonical(images)), parsed=parsed)


def projection(task, result):
    require(type(result) is list, "result")
    if task in CASES:
        seen = set()
        for pair in result:
            require(type(pair) is tuple and len(pair) == 2, "pair")
            for h in pair:
                require(id(h) not in seen, "alias")
                seen.add(id(h))
        return [[inspect_header(h) for h in pair] for pair in result]
    if task == "schema":
        for row in result:
            require(type(row) is tuple and len(row) == 3 and type(row[2]) is list, "table shape")
            require(type(row[0]) is type(row[1]) is int, "layout")
            for col in row[2]:
                require(
                    type(col) is tuple and len(col) == 2 and all(type(x) is str for x in col),
                    "field",
                )
    elif task == "cos":
        for row in result:
            require(
                type(row) is tuple and tuple(map(type, row)) == (str, str, float, int, int),
                "COS row",
            )
    else:
        raise ValueError(task)
    return result
