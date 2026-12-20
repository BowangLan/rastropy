"""Selection order, missing metadata, nod arithmetic and direct/reused readers."""

from contextlib import nullcontext

import pytest
from astropy.io import fits

import rastropy as rt
from examples.jwst_exposure_groups import DEFAULT, SETTING, groups, select


def rate(folder, index, *, grating="G235M", imprint=None, exp="NRS_FIXEDSLIT"):
    path = folder / f"exp-{index}.fits"
    image = fits.PrimaryHDU()
    header = image.header
    header.update(dict(zip(SETTING, DEFAULT, strict=True)))
    header["GRATING"] = grating
    header["EXP_TYPE"] = exp
    header["PROGRAM"] = "00001"
    header["PATTTYPE"] = "3-POINT-NOD"
    header["PATT_NUM"] = index + 1
    header["SUBPXPTS"] = 2
    if imprint is not None:
        header["IS_IMPRT"] = imprint
    image.writeto(path)
    return path


@pytest.mark.parametrize("reuse", [True, False])
@pytest.mark.parametrize("mode", ["stock", "fixed", "ordinary"])
def test_selection_and_nods(tmp_path, mode, reuse):
    a = rate(tmp_path, 0)
    b = rate(tmp_path, 1, imprint=True)
    c = rate(tmp_path, 2, imprint=False)
    d = rate(tmp_path, 3, grating="PRISM")
    e = rate(tmp_path, 4, exp="NRS_IFU")
    files = [c, b, e, d, a, c]
    initial = {path: path.read_bytes() for path in files}
    start = (
        rt.accelerate_fits_getval(assume_immutable=mode == "fixed")
        if mode != "stock"
        else nullcontext()
    )
    with start:
        ordinary, imprints = select(iter(files), read_once=reuse)
        assert ordinary == [c, a, c] and imprints == [b]
        result = groups(iter(files), read_once=reuse)
        assert [row[0] for row in result] == [c, b, d, a, c]
        assert [row[4] for row in result] == [1, 0, 1, 0, 1]
        assert all(row[1] == "00001" and row[3] == "3-POINT-NOD" for row in result)
        assert result[2][-2:] == ([d], [])
        for i in (0, 1, 3, 4):
            assert result[i][2] == DEFAULT and result[i][-2:] == (ordinary, imprints)
        result[0][-2].clear()
        assert result[1][-2] == [c, a, c]
        assert groups([], read_once=reuse) == []
        assert select([], read_once=reuse) == ([], [])
    assert all(p.read_bytes() == before for p, before in initial.items())


@pytest.mark.parametrize("reuse", [True, False])
def test_missing_mandatory_key_and_unusable_step(tmp_path, reuse):
    path = rate(tmp_path, 1)
    fits.setval(path, "SUBPXPTS", value=0)
    with rt.accelerate_fits_getval(), pytest.raises(ZeroDivisionError):
        groups([path], read_once=reuse)
    fits.delval(path, "FILTER")
    for context in (
        nullcontext(),
        rt.accelerate_fits_getval(),
        rt.accelerate_fits_getval(assume_immutable=True),
    ):
        with context, pytest.raises(KeyError) as exc:
            select([path], read_once=reuse)
        assert exc.value.args == ("Keyword 'FILTER' not found.",)


def test_read_once_control_opens_one_header_per_distinct_path(tmp_path, monkeypatch):
    files = [rate(tmp_path, i) for i in range(5)]
    old = fits.getheader
    seen = []

    def count(path, **kw):
        seen.append(path)
        return old(path, **kw)

    monkeypatch.setattr(fits, "getheader", count)
    groups(files + files, read_once=True)
    assert seen == files
    select(files + files, read_once=True)
    assert seen == files + files
