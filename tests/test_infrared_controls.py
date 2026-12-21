"""Catalog matching must be independent of photometry and downstream flags."""

import pytest

from docs.benchmarks.infrared_controls import catalog as c


def source(i=0, *, arcsec=0.0, **kw):
    name = f"J0000{i:02d}.00+000000.0"
    return c.Source(name, str(i), arcsec / 3600, 0.0, 12800, 20, 12600, 30, 90000)._replace(**kw)


def host(i, star):
    return c.Host(i, star.name, star.ra, star.dec)


@pytest.mark.parametrize(
    "changes,ok",
    [
        (dict(w1=13300, w2=12900), True),
        (dict(w1=13301, w2=12901), False),
        (dict(w1=13001), False),
        (dict(w2=12400), True),
        (dict(e1=30, e2=20), True),
        (dict(e2=19), False),
        (dict(e1=31), False),
        (dict(e1=0), False),
        (dict(probability=89999), False),
    ],
)
def test_exact_match_limits(changes, ok):
    a, b = source(), source(1, **changes)
    assert (c.cost(a, b) is not None) == ok
    assert c.cost(a, b) == c.cost(b, a)


def test_integer_metric_and_precision():
    assert c.fixed("14.009") == 14009
    assert c.fixed("0.90000", 100_000) == 90000
    with pytest.raises(ValueError):
        c.fixed("0.0005")
    assert c.cost(source(), source(1, w1=12801, w2=12602, e1=21)) == 1 + 4 + 4 + 25


def test_distances_include_wrap_and_pole():
    x = source(1, arcsec=359.999 * 3600)
    y = source(2, arcsec=3.6)
    assert c.distance(x, y) == 7_200_000
    assert c.distance(x._replace(dec=90), y._replace(ra=180, dec=90)) == 0


def test_two_hosts_share_one_option_and_priority_is_fixed():
    a, b, good, next_best = source(1), source(2), source(3, arcsec=30), source(4, arcsec=600)
    published = [host(1, a), host(2, b)]
    fields = {1: [a, good, next_best, b], 2: [b, next_best, a, good]}
    counts, options, ranked = c.choose(published, fields)
    assert [x["status"] for x in counts] == ["paired", "paired"]
    assert [x["available"] for x in counts] == [2, 2]
    assert [x["unused"] for x in counts] == [2, 1]
    assert [r["name"] for r in ranked] == [good.name, next_best.name]
    assert ranked[1]["distance_uas"] == 600_000_000
    assert len(options) == 6
    fields[2].remove(next_best)
    assert c.choose(published, fields)[0][1]["status"] == "reserved"
    with pytest.raises(ValueError):
        c.choose(published[::-1], fields)


def test_no_ambiguous_or_nearby_counterparts():
    x, other = source(1), source(2, arcsec=100)
    published = [host(1, x), host(2, other._replace(name="WISEA " + other.name))]
    candidates = [
        x,
        other,
        source(3, arcsec=29.999999),
        source(4, arcsec=600.000001),
        source(5, arcsec=110),
        source(6, arcsec=70),
        source(6, arcsec=80),
    ]
    assert c.choose(published, {1: candidates})[0][0]["status"] == "no-neighbor"
    assert c.choose(published, {1: candidates + [x]})[0][0]["status"] == "identity"
    candidates.append(source(7, arcsec=110.000001))
    matches = c.choose(published, {1: candidates})[2]
    assert len(matches) == 1 and matches[0]["name"] == source(7).name


def test_all_catalog_rows_are_accounted_for():
    objects = c.hosts()
    chunks = list(c.batches(objects))
    assert len(objects) == 823
    assert sum(len(g) for _, g in chunks) == 676
    assert len(set(key for key, _ in chunks)) == len(chunks)
    assert all(len(g) <= 20 for _, g in chunks)
