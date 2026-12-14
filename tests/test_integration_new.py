"""Cross-module state and persistence of local Time/Table/WCS/SkyCoord classes."""

import pickle
import warnings

import astropy.coordinates as ac
import astropy.table as at
import astropy.time as ati
import astropy.wcs as aw
import numpy as np
import pytest
from astropy import units as u
from astropy.io.misc import yaml

import rastropy.coordinates as rc
import rastropy.table as rt
import rastropy.time as rti
import rastropy.wcs as rw
from rastropy import capture_dispatch


def same_time(actual, expected):
    assert actual.scale == expected.scale
    assert actual.format == expected.format
    assert actual.precision == expected.precision
    assert actual.shape == expected.shape
    np.testing.assert_array_equal(actual.jd1, expected.jd1)
    np.testing.assert_array_equal(actual.jd2, expected.jd2)
    np.testing.assert_array_equal(actual.mask, expected.mask)
    np.testing.assert_array_equal(actual.isot, expected.isot)


def same_table(actual, expected):
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta
    for key in actual.colnames:
        left, right = actual[key], expected[key]
        assert left.info.description == right.info.description
        assert left.info.meta == right.info.meta
        assert left.shape == right.shape
        if isinstance(right, ati.Time):
            same_time(left, right)
        elif isinstance(right, ac.SkyCoord):
            assert left.frame.is_equivalent_frame(right.frame)
            np.testing.assert_allclose(
                left.spherical.lon.deg, right.spherical.lon.deg, rtol=0, atol=1e-10
            )
            np.testing.assert_allclose(
                left.spherical.lat.deg, right.spherical.lat.deg, rtol=0, atol=1e-11
            )
            np.testing.assert_array_equal(left.mask, right.mask)
        else:
            assert left.dtype == right.dtype
            assert getattr(left, "unit", None) == getattr(right, "unit", None)
            np.testing.assert_array_equal(left, right)
            if hasattr(right, "mask"):
                np.testing.assert_array_equal(left.mask, right.mask)


def wcs_pair():
    reference = aw.WCS(naxis=2)
    reference.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    reference.wcs.crpix = [256.25, 255.75]
    reference.wcs.crval = [180, 45]
    reference.wcs.cdelt = [-0.01, 0.01]
    reference.wcs.set()
    return rw.WCS(reference.to_header()), reference


@pytest.mark.parametrize(
    "container,reference_container", [(rt.Table, at.Table), (rt.QTable, at.QTable)]
)
def test_full_catalog_time_wcs_coordinate_and_ecsv_pipeline(
    tmp_path, container, reference_container
):
    wcs, reference_wcs = wcs_pair()
    pixels = np.random.default_rng(19).uniform(128, 384, (8192, 2))
    dates = 59000 + np.arange(len(pixels)) * 1e-7
    with capture_dispatch() as audit:
        sky = wcs.pixel_to_world(pixels[:, 0], pixels[:, 1])
        galaxy = rc.SkyCoord(sky).galactic
        epochs = rti.Time(dates, format="mjd", scale="tai", precision=9)
        labels = epochs.isot
    refsky = reference_wcs.pixel_to_world(pixels[:, 0], pixels[:, 1])
    refgalaxy = refsky.galactic
    refe = ati.Time(dates, format="mjd", scale="tai", precision=9)
    np.testing.assert_array_equal(labels, refe.isot)
    assert {"wcs.WCS.all_pix2world", "coordinates.SkyCoord.transform_to", "time.format"} <= {
        operation for (operation, backend, _), count in audit.items() if backend == "rust" and count
    }
    tables = []
    for cls, coordinate, time in [
        (container, galaxy, epochs),
        (reference_container, refgalaxy, refe),
    ]:
        table = cls(
            {
                "id": np.arange(len(pixels), dtype=np.int64) % 8,
                "sky": coordinate,
                "epoch": time,
                "flux": np.linspace(1, 2, len(pixels)) * u.Jy,
            },
            meta={"header": reference_wcs.to_header_string(), "release": {"version": 1}},
        )
        table["epoch"].info.description = "Exposure epoch"
        table["epoch"].info.meta = {"clock": "survey"}
        table["sky"].info.description = "Galactic positions"
        tables.append(table)
    actual, expected = tables
    with capture_dispatch() as group_audit:
        grouped = actual.group_by("id")
    reference_grouped = expected.group_by("id")
    same_table(grouped, reference_grouped)
    # Astropy must retain ownership of grouping SkyCoord and Time payloads.
    # Its extracted ID-only table can sort independently of those mixins.
    expected_routes = {
        ("table.group_by", "astropy", "unsupported table/key or small workload"): 1,
    }
    if np.__version__ == "2.5.5":
        expected_routes[("table.argsort", "rust", "radix")] = 1
    assert group_audit == expected_routes
    np.testing.assert_array_equal(grouped.groups.indices, reference_grouped.groups.indices)
    left, right = tmp_path / "local.ecsv", tmp_path / "reference.ecsv"
    actual.write(left)
    expected.write(right)
    assert "rastropy.coordinates" not in left.read_text()
    assert "rastropy.time" not in left.read_text()
    restored = container.read(left)
    restored_reference = reference_container.read(right)
    assert type(restored) is container
    assert type(restored["epoch"]) is ati.Time
    assert type(restored["sky"]) is ac.SkyCoord
    same_table(restored, restored_reference)
    restored_wcs = rw.WCS(restored.meta["header"])
    np.testing.assert_allclose(
        restored_wcs.all_pix2world(pixels.copy(), 0),
        reference_wcs.all_pix2world(pixels.copy(), 0),
        rtol=0,
        atol=1e-10,
    )
    # Pickle preserves local classes; reference ECSV tags intentionally do not.
    pickled = pickle.loads(pickle.dumps(actual))
    assert type(pickled) is container
    assert type(pickled["epoch"]) is rti.Time
    assert type(pickled["sky"]) is rc.SkyCoord
    same_table(pickled, expected)


@pytest.mark.parametrize("location", [False, True])
@pytest.mark.parametrize("masked", [False, True])
def test_time_yaml_reference_tags_location_masks_and_cache(location, masked):
    kwargs = (
        {"location": ac.EarthLocation.from_geodetic(13 * u.deg, 52 * u.deg, 40 * u.m)}
        if location
        else {}
    )
    dates = np.linspace(59000, 59001, 512)
    actual = rti.Time(dates, format="mjd", scale="utc", precision=8, **kwargs)
    expected = ati.Time(dates, format="mjd", scale="utc", precision=8, **kwargs)
    if masked:
        actual[::7] = np.ma.masked
        expected[::7] = np.ma.masked
    np.testing.assert_array_equal(actual.isot, expected.isot)
    outcomes = []
    for time in (actual, expected):
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            try:
                serialized = yaml.dump(time)
                restored = yaml.load(serialized)
                failure = None
            except Exception as exc:
                serialized, restored, failure = None, None, (type(exc), str(exc))
        outcomes.append(
            (serialized, restored, failure, [(w.category, str(w.message)) for w in captured])
        )
    assert outcomes[0][2:] == outcomes[1][2:]
    if outcomes[0][2] is None:
        assert "rastropy" not in outcomes[0][0]
        assert type(outcomes[0][1]) is ati.Time
        same_time(outcomes[0][1], outcomes[1][1])
        if location:
            np.testing.assert_array_equal(outcomes[0][1].location, outcomes[1][1].location)


@pytest.mark.parametrize("join_type", ["inner", "outer", "left", "right"])
def test_mixin_join_preserves_fallback_masks_and_time_state(join_type):
    size = 5000
    date_values = np.linspace(59000, 59001, size)
    local_left = rt.Table(
        {
            "id": np.arange(size, dtype=np.int64),
            "epoch": rti.Time(date_values, format="mjd", scale="tai", precision=8),
        }
    )
    local_right = rt.Table(
        {
            "id": np.arange(size // 2, size + size // 2, dtype=np.int64),
            "flux": np.linspace(1, 2, size) * u.Jy,
        }
    )
    reference_left = at.Table(
        {
            "id": np.arange(size, dtype=np.int64),
            "epoch": ati.Time(date_values, format="mjd", scale="tai", precision=8),
        }
    )
    reference_right = at.Table(local_right)
    with capture_dispatch() as audit:
        got = rt.join(local_left, local_right, keys="id", join_type=join_type)
    wanted = at.join(reference_left, reference_right, keys="id", join_type=join_type)
    same_table(got, wanted)
    assert all(
        backend == "astropy" for (operation, backend, _) in audit if operation != "time.format"
    )
    assert any(
        operation == "table.join" and backend == "astropy" for operation, backend, _ in audit
    )
    np.testing.assert_array_equal(local_left["epoch"].jd1, reference_left["epoch"].jd1)
    np.testing.assert_array_equal(local_left["epoch"].jd2, reference_left["epoch"].jd2)


def test_native_numeric_projection_of_a_mixin_table_retains_metadata():
    ids = np.random.default_rng(51).integers(0, 12, 5000, dtype=np.int64)
    full = rt.QTable(
        {
            "id": ids,
            "epoch": rti.Time(np.linspace(59000, 59001, 5000), format="mjd"),
            "flux": np.linspace(1, 2, 5000) * u.Jy,
        },
        meta={"release": 2},
    )
    numeric = full[["id", "flux"]]
    with capture_dispatch() as audit:
        grouped = numeric.group_by("id")
    expected = at.QTable(numeric).group_by("id")
    same_table(grouped, expected)
    assert any(
        operation == "table.group_by" and backend == "rust" for operation, backend, _ in audit
    )
    assert full.colnames == ["id", "epoch", "flux"]
    np.testing.assert_array_equal(full["id"], ids)
