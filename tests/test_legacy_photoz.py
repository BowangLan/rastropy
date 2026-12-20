"""The DR9 example checks row identity and preserves nonstandard flux units."""

import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.table import Table

import rastropy as rt
from examples.legacy_photoz import KEYS, OUTPUT, PHOTO, REDSHIFT, catalog, combine, prepare
from rastropy.table import _horizontal


def pair():
    ids = dict(
        RELEASE=np.full(8, 9011, dtype=">i2"),
        BRICKID=np.arange(8, dtype=">i4") // 4,
        OBJID=np.arange(8, dtype=">i4") % 4,
    )
    data = dict(ids)
    z = dict(ids)
    for i, key in enumerate(PHOTO[len(KEYS) :]):
        data[key] = np.arange(8, dtype=">f8" if key in ("RA", "DEC") else ">f4") + i
    for key in REDSHIFT[len(KEYS) :]:
        z[key] = np.linspace(0.1, 0.5, 8, dtype=">f4")
    data["FLUX_R"] = np.array([1, -1, 2, -0.0, 3, 2, 10, 1], dtype=">f4")
    data["TYPE"] = np.array(["PSF", "EXP"] * 4, dtype="S3")
    data["DCHISQ"] = np.arange(40, dtype=">f4").reshape(8, 5)
    data["DUPLICATED"] = np.arange(8) % 2 == 0
    z["Z_PHOT_MEDIAN"] = np.array([1, 1, 0, 2, -1, 1, 3, np.nan], dtype=">f4")
    z["Z_PHOT_STD"] = np.array([0.02] * 5 + [0.1, np.nextafter(np.float32(0.1), 0), 0], ">f4")
    photo = Table(data, meta={"SURVEY": "DR9"})
    photo["RA"].unit = photo["DEC"].unit = u.deg
    photo["FLUX_R"].unit = u.Unit("nanomaggy", format="fits", parse_strict="silent")
    return photo, Table(z)


@pytest.mark.parametrize("project", [False, True])
@pytest.mark.parametrize("key", [*KEYS, None])
def test_reject_misaligned_inputs_before_stacking(key, project):
    a, b = pair()
    if key is not None:
        b[key][-1] += 1
    else:
        b = b[:-1]
    with (
        rt.accelerate_hstack(),
        rt.capture_dispatch() as calls,
        pytest.raises(ValueError, match="row counts" if key is None else key),
    ):
        prepare(a, b, project=project)
    assert not calls


def test_all_columns_and_projected_columns_produce_same_file(tmp_path):
    a, b = pair()
    left, right = tmp_path / "sweep.fits", tmp_path / "sweep-pz.fits"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", u.UnitsWarning)
        a.write(left)
        b.write(right)
    outputs = []
    messages = []

    def run(project, active):
        dest = tmp_path / f"out-{project}-{active}.fits"

        def stack(tables):
            out = combine(tables)
            assert len(out.columns) == (19 if project else 22)
            assert out["RA"].unit is u.deg
            assert out["FLUX_R"].unit is tables[0]["FLUX_R"].unit
            assert out["RELEASE_photo"].tobytes() == out["RELEASE_z"].tobytes()
            return out

        with warnings.catch_warnings(record=True) as caught, rt.capture_dispatch() as calls:
            warnings.simplefilter("always")
            result = catalog(left, right, dest, project=project, stack=stack)
        assert calls[("table.hstack", "rust", "equal rows")] == int(
            active and _horizontal._supported()
        )
        assert result.colnames == list(OUTPUT)
        assert result["BRICKID"].tolist() == [0, 1]
        assert result["OBJID"].tolist() == [0, 2]
        assert result.meta["SURVEY"] == "DR9"
        with fits.open(dest) as file:
            file.verify("exception")
            assert file[1].header["TUNIT7"] == "nanomaggy"
        outputs.append(dest.read_bytes())
        messages.append([(item.category, str(item.message)) for item in caught])

    for project in (False, True):
        run(project, False)
        with rt.accelerate_hstack():
            run(project, True)
    assert len(set(outputs)) == 1
    assert all(m == messages[0] for m in messages)
    assert messages[0] and all(c is u.UnitsWarning for c, _ in messages[0])
