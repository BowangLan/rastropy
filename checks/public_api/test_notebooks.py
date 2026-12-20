"""Integrity checks for the pinned public notebook sample and its call recognizer."""

import ast
from collections import Counter
from copy import deepcopy

import pytest

from docs.benchmarks.development218.direct_calls import calls
from docs.benchmarks.development229.survey import identify
from docs.benchmarks.development368.collect import GROUPS, collection
from docs.benchmarks.development368.scan import hits, inspect_source, parse_cell
from docs.benchmarks.development368.survey import (
    accepted,
    new_names,
    notebooks,
    plain,
    summary,
)


def source(*code):
    return dict(
        nbformat=4,
        metadata=dict(language_info=dict(name="python")),
        cells=[
            dict(cell_type="markdown", source="import astropy\\nfake()"),
            *(dict(cell_type="code", source=c, outputs=[{"text": "fits.open()"}]) for c in code),
        ],
    )


def test_notebook_counts_and_project_overlap():
    rows = notebooks()
    result = summary()
    assert len(rows) == len({r["code"] for r in rows}) == 313
    assert [sum(collection(r["repo"]) == g for r in rows) for g in GROUPS] == [
        28,
        77,
        18,
        41,
        38,
        10,
        101,
    ]
    assert sum(r["cells"] for r in rows) == 7035
    assert sum(plain(r) for r in rows) == 110
    assert sum(bool(r["calls"]) for r in rows) == 214
    assert sum(r["imports"] for r in rows) == 228
    assert Counter(k for r in rows for k in r["review"].values()) == {
        "filtered": 259,
        "magic": 86,
        "unparsed": 20,
    }
    assert len(result) == 290
    assert len({k for k, v in result.items() if v["notebooks"]}) == 99
    assert len({k for k, v in result.items() if v["libraries"]}) == 260
    assert len(new_names()) == 30
    assert sum(result[k]["sites"] for k in new_names()) == 451
    assert [(r["notebooks"], r["libraries"]) for r in list(result.values())[:3]] == [
        (106, 7),
        (62, 4),
        (53, 3),
    ]


def test_notebook_names_resolve():
    states = Counter(
        identify({"target": key})[0] for key, row in summary().items() if row["notebooks"]
    )
    assert states == {"shared": 78, "distinct": 21}


@pytest.mark.parametrize(
    "change", ["duplicate_path", "cell", "source", "unknown", "binding", "count", "wildcard"]
)
def test_damaged_observations(change):
    a = notebooks()[0]
    b = deepcopy(a)
    b["path"] = "different.ipynb"
    if change == "duplicate_path":
        b["path"] = a["path"]
    elif change == "cell":
        b["review"]["0"] = "magic"
    elif change == "source":
        b["code"] = "changed"
    elif change == "unknown":
        b["review"]["1"] = "unexpected"
    elif change == "binding":
        b["imports"] = False
    elif change == "wildcard":
        b["wildcard"] = True
    elif change == "count":
        b["calls"]["astropy.table.Table"] = True
    with pytest.raises(ValueError):
        list(accepted([a, b]))


def test_deduplication_ignores_outputs_and_markdown():
    row = notebooks()[0]
    assert list(accepted([row, dict(row, path="elsewhere")])) == [row]
    a = source("from astropy.table import Table", ["Table()\r\n", "Table()\n"])
    b = source("from astropy.table import Table\n", "Table()\nTable()")
    a["cells"][0]["source"] = "More prose"
    a["cells"][1]["outputs"] = []
    assert inspect_source(a) == inspect_source(b)
    assert inspect_source(a)["calls"] == {"astropy.table.Table": 2}
    assert inspect_source(source(" \n")) == {"exclude": "no source"}


@pytest.mark.parametrize(
    "case",
    [
        "import astropy.io.fits as fi\nfi.open('example')",
        "from astropy.table import Table as T\nT.read(path)\nT()",
        "from astropy import units as u\ndef f(x):\n    return u.Quantity(x)",
        "import astropy as a\na.io.fits.open('a')\na.io.fits.open('b')",
        "from astropy.io import fits\nfits.getdata(fits.getval(path, 'X'))",
    ],
)
def test_plain_python_agrees_with_release_reader(case):
    expected = Counter(k for k, _ in calls(case, "example.py"))
    assert expected
    assert Counter(hits(ast.parse(case))) == inspect_source(source(case))["calls"] == expected


@pytest.mark.parametrize(
    "case",
    [
        ["Table()", "from astropy.table import Table"],
        ["from astropy.table import Table", "def f(Table):\n    return Table()"],
        ["from astropy.table import Table", "Table()", "Table = other"],
        ["from astropy.table import Table", "from foo import *", "Table()"],
        ["from astropy.table import Table", "from other import Table", "Table()"],
        ["if enabled:\n    from astropy.table import Table", "Table()"],
        ["from astropy.table import Table", "obj = Table", "obj()"],
        ["from astropy.table import Table", "table.write(path)"],
        ["from astropy.table import Table", "%%bash\nTable()"],
        ["from astropy.table import Table", "Table()\nif"],
        ["from astropy.table import Table", "value = '''\n!Table()\n'''"],
        ["from astropy.table import Table", "help = 'Table()'"],
    ],
)
def test_rejected_roots_and_partial_syntax(case):
    assert not inspect_source(source(*case))["calls"]


def test_magics_and_cell_boundaries():
    parsed = inspect_source(
        source(
            "from astropy.io import fits",
            "%matplotlib inline\nfits.info('x')",
            "%%time\nfits.getval('x','SCI')",
            "fits.info?",
            "!echo OK\nfits.open('a')",
        )
    )
    assert parsed["calls"] == {"astropy.io.fits.open": 1, "astropy.io.fits.info": 1}
    assert parsed["review"] == {"2": "filtered", "3": "magic", "4": "unparsed", "5": "filtered"}
    assert parse_cell("x = (13\n% 5)")[1] == "plain"
    assert parse_cell("!echo \\\n  fits.open()")[1] == "unparsed"


def test_pinned_dispatch_evidence():
    import json

    from docs.benchmarks.development368.collect import HERE

    data = json.loads((HERE / "dispatch.json").read_bytes())
    census = summary()
    assert data.keys() == census.keys()
    native = set()
    for key, modes in data.items():
        assert set(modes) == {"astropy", "auto"}
        for mode, events in modes.items():
            for _, implementation, _, count in events:
                assert type(count) is int and count > 0
                if implementation == "rust":
                    assert mode == "auto"
                    native.add(key)
    assert len(native) == 8
    assert sum(census[k]["notebooks"] > 0 for k in native) == 5


@pytest.mark.parametrize("mobile", [False, True])
def test_chart_tracks_whole_source_fraction(mobile):
    from xml.etree import ElementTree

    from docs.benchmarks.development368.report import chart

    result = summary()
    rows = [v for v in result.values() if v["notebooks"] >= 25 or v["libraries"] >= 7]
    root = ElementTree.fromstring(chart(result, mobile))
    for group, meta in zip(root.findall("{*}g"), rows, strict=True):
        for track, key, total, cls in zip(
            group.findall("{*}rect[@class='track']"),
            ("notebooks", "libraries"),
            (313, 10),
            ("book", "lib"),
            strict=True,
        ):
            bars = group.findall(f"{{*}}rect[@class='{cls}']")
            if not meta[key]:
                assert bars == []
                continue
            (bar,) = bars
            assert bar.get("x") == track.get("x") and bar.get("y") == track.get("y")
            assert float(bar.get("width")) == pytest.approx(
                float(track.get("width")) * meta[key] / total, abs=0.00051
            )
        label, book, library = [t.text for t in group.findall("{*}text")]
        assert label == group.get("data-name")
        assert int(book.split()[0]) == meta["notebooks"]
        assert int(library.split()[0]) == meta["libraries"]
        if meta["notebooks"]:
            assert "(0%)" not in book
