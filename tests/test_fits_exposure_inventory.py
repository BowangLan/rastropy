"""Preserve COS membership order, failures, table layouts and independent header objects."""

from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits
from astropy.table import Table

import rastropy as rt
from examples.fits_exposure_inventory import catalog_schemas, cos_inventory, header_pairs


def create(folder):
    ids = ("AB001", "AB002")
    asn = folder / "test_asn.fits"
    table = Table(
        dict(
            MEMNAME=[ids[1], "AB003", ids[0], ids[1]],
            MEMTYPE=["EXP-FP", "PROD-FP", "EXP-FP", "EXP-FP"],
        )
    )
    table.write(asn)
    paths = []
    for i, name in enumerate(ids):
        h = fits.PrimaryHDU()
        h.header.update(ASN_ID="TEST", CENWAVE=1280 + i, FPPOS=i + 1)
        events = fits.BinTableHDU.from_columns(
            [
                fits.Column(name="TIME", format="D", array=np.zeros(i)),
                fits.Column(name="X", format="I", array=np.zeros(i, dtype="i2")),
            ],
            name="EVENTS",
        )
        events.header["EXPTIME"] = i * 34.5
        p = folder / f"{name.lower()}_rawtag_a.fits"
        fits.HDUList([h, events]).writeto(p)
        paths.append(p)
    return asn, paths


@pytest.mark.parametrize("fact", [nullcontext, rt.accelerate_fits, rt.accelerate_fits_getheader])
@pytest.mark.parametrize("once", [True, False])
def test_time_schema_and_ownership(fact, once, tmp_path):
    asn, paths = create(tmp_path)
    original = {p: p.read_bytes() for p in (asn, *paths)}
    second = ("TEST", "AB002", 34.5, 1281, 2)
    first = ("TEST", "AB001", 0.0, 1280, 1)
    with fact():
        assert cos_inventory(iter([asn]), open_once=once) == [second, first, second]
        columns = [("TIME", "D"), ("X", "I")]
        assert catalog_schemas(paths, open_once=once) == [(0, 10, columns), (1, 10, columns)]
        pairs = header_pairs(paths + paths, open_once=once)
        assert all(type(h) is fits.Header for pair in pairs for h in pair)
        pairs[0][0]["CENWAVE"] = 14
        pairs[1][1]["EXPTIME"] = -1
        assert pairs[2][0]["CENWAVE"] == 1280 and pairs[3][1]["EXPTIME"] == 34.5
        assert header_pairs([], open_once=once) == []
        assert cos_inventory([], open_once=once) == []
        assert catalog_schemas([], open_once=once) == []
    assert original == {p: p.read_bytes() for p in original}


@pytest.mark.parametrize("once", [True, False])
def test_missing_file_and_keyword(once, tmp_path):
    asn, paths = create(tmp_path)
    fits.delval(paths[0], "CENWAVE")
    with rt.accelerate_fits_getheader():
        with pytest.raises(KeyError, match="CENWAVE"):
            cos_inventory([asn], open_once=once)
        paths[1].unlink()
        with pytest.raises(FileNotFoundError):
            cos_inventory([asn], open_once=once)
        with pytest.raises(FileNotFoundError):
            catalog_schemas(paths, open_once=once)


def test_hdu_reads_per_member(tmp_path, monkeypatch):
    asn, paths = create(tmp_path)
    calls = []
    raw = fits.getheader

    def spy(path, *args, **kw):
        calls.append((path, kw.get("ext", 0)))
        return raw(path, *args, **kw)

    monkeypatch.setattr(fits, "getheader", spy)
    cos_inventory([asn])
    assert calls == [(p, e) for p in [paths[1], paths[0], paths[1]] for e in (0, 1, 0, 0)]
    calls.clear()
    cos_inventory([asn], open_once=True)
    assert calls == []
