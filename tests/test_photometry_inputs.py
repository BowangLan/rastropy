"""Observed-input integrity, schema and resource-bound checks; no downloads."""

import io
import json
import tarfile
from pathlib import Path

import numpy as np
import pytest

from benchmarks import photometry


def data_row(times=None, magnitudes=None, errors=None, ra=13.5, dec=-1.25):
    times = [51000.1, 51000.2, 51000.3, 51000.4, 51000.5] if times is None else times
    magnitudes = [18.1, 17.2, 16.3, 15.4, 14.5] if magnitudes is None else magnitudes
    errors = [0.01, 0.02, 0.03, 0.04, 0.05] if errors is None else errors
    values = [ra, dec]
    for triplet in zip(times, magnitudes, errors, strict=True):
        values.extend(triplet)
    return " ".join(map(str, values)) + "\n"


def make_archive(tmp_path, members, name="input.tar.gz", pax_headers=None):
    destination = tmp_path / name
    with tarfile.open(destination, "w:gz", format=tarfile.PAX_FORMAT) as archive:
        for member_name, payload in members:
            if isinstance(member_name, tarfile.TarInfo):
                archive.addfile(member_name)
                continue
            if isinstance(payload, str):
                payload = payload.encode("ascii")
            info = tarfile.TarInfo(member_name)
            info.size = len(payload)
            if pax_headers:
                info.pax_headers = pax_headers
            archive.addfile(info, io.BytesIO(payload))
    return destination


def test_original_slots_specific_band_times_and_exact_large_ids(tmp_path):
    wide_id = 2**53 + 1
    path = make_archive(
        tmp_path,
        [
            (f"table1/{wide_id}.dat", data_row() + data_row(times=[1, 2, 3, 4, 5])),
            ("table1/17.dat", data_row(ra=2, dec=3)),
            ("table1/0README", "original metadata\n"),
        ],
    )
    loaded = photometry.load_photometry_archive(path)
    arrays = loaded.arrays
    assert set(arrays) == {
        "source_id",
        "source_row",
        "band",
        "mjd",
        "magnitude",
        "magnitude_error",
        "valid",
        "ra",
        "dec",
    }
    expected_dtypes = {
        "source_id": "int64",
        "source_row": "int32",
        "band": "uint8",
        "mjd": "float64",
        "magnitude": "float64",
        "magnitude_error": "float64",
        "valid": "bool",
        "ra": "float64",
        "dec": "float64",
    }
    for name, array in arrays.items():
        assert array.shape == (15,)
        assert array.dtype == np.dtype(expected_dtypes[name])
        assert type(array) is np.ndarray
        assert array.flags.c_contiguous
    np.testing.assert_array_equal(arrays["source_id"], [wide_id] * 10 + [17] * 5)
    np.testing.assert_array_equal(arrays["source_row"], [1] * 5 + [2] * 5 + [1] * 5)
    np.testing.assert_array_equal(arrays["band"], [0, 1, 2, 3, 4] * 3)
    np.testing.assert_array_equal(
        arrays["mjd"][:10], [51000.1, 51000.2, 51000.3, 51000.4, 51000.5, 1, 2, 3, 4, 5]
    )
    np.testing.assert_array_equal(arrays["magnitude"][:5], [18.1, 17.2, 16.3, 15.4, 14.5])
    np.testing.assert_array_equal(arrays["magnitude_error"][:5], [0.01, 0.02, 0.03, 0.04, 0.05])
    np.testing.assert_array_equal(arrays["ra"], [13.5] * 10 + [2] * 5)
    np.testing.assert_array_equal(arrays["dec"], [-1.25] * 10 + [3] * 5)
    assert arrays["valid"].all()
    metadata = loaded.metadata
    assert metadata["official_visit_ids"] is False
    assert metadata["matches_pinned_archive"] is False
    assert metadata["schema"]["magnitude"]["unit"] == "mag"
    assert metadata["schema"]["mjd"]["unit"] == "day"
    assert metadata["summary"]["sources"] == 2
    assert metadata["summary"]["raw_source_rows"] == 3
    assert metadata["summary"]["valid_source_band_groups"] == 10
    assert metadata["summary"]["valid_by_band"] == dict.fromkeys(photometry.BANDS, 3)
    assert metadata["layout"]["file_bytes"] == path.stat().st_size
    assert metadata["layout"]["rows_upper_bound"] >= 15
    json.dumps(metadata, allow_nan=False)


def test_validity_flags_keep_legitimate_negative_and_zero_magnitudes(tmp_path):
    path = make_archive(
        tmp_path, [("table1/1.dat", data_row(magnitudes=[-0.1, -99.99, -99.98, -100, 0]))]
    )
    loaded = photometry.load_photometry_archive(path)
    np.testing.assert_array_equal(loaded.arrays["valid"], [True, False, True, True, True])
    np.testing.assert_array_equal(loaded.arrays["magnitude"], [-0.1, -99.99, -99.98, -100, 0])
    assert loaded.metadata["summary"]["slots"] == 5
    assert loaded.metadata["summary"]["invalid_slots"] == 1


def test_nonfinite_time_magnitude_error_and_nonpositive_error_are_invalid(tmp_path):
    first = data_row(
        times=[np.nan, np.inf, 2, 3, 4],
        magnitudes=[1, 1, np.nan, np.inf, 1],
        errors=[1, 1, 1, 1, np.inf],
    )
    second = data_row(errors=[0, -1, np.nan, np.inf, 1], ra=np.nan, dec=np.inf)
    loaded = photometry.load_photometry_archive(
        make_archive(tmp_path, [("table1/1.dat", first + second)])
    )
    np.testing.assert_array_equal(loaded.arrays["valid"], [False] * 9 + [True])
    assert np.isnan(loaded.arrays["ra"][-1])
    assert np.isinf(loaded.arrays["dec"][-1])


def test_equal_times_are_not_deduplicated_and_comments_are_not_data_rows(tmp_path):
    row = data_row(times=[1] * 5)
    path = make_archive(tmp_path, [("table1/1.dat", "# comment\n\n" + row + "\n" + row)])
    loaded = photometry.load_photometry_archive(path)
    assert loaded.arrays["mjd"].size == 10
    np.testing.assert_array_equal(loaded.arrays["source_row"], [1] * 5 + [2] * 5)
    assert loaded.metadata["summary"]["raw_source_rows"] == 2


def test_all_invalid_photometry_is_preserved_as_raw_slots(tmp_path):
    path = make_archive(tmp_path, [("table1/0.dat", data_row(magnitudes=[-99.99] * 5))])
    loaded = photometry.load_photometry_archive(path)
    assert loaded.arrays["valid"].shape == (5,)
    assert not loaded.arrays["valid"].any()
    assert loaded.metadata["summary"]["valid_source_band_groups"] == 0


def test_minimum_row_bound_handles_final_line_without_newline(tmp_path):
    row = " ".join(["1"] * 17)
    assert len(row) == photometry.MIN_DATA_ROW_BYTES
    path = make_archive(tmp_path, [("table1/1.dat", row)])
    assert photometry.photometry_layout(path)["rows_upper_bound"] == 5
    assert len(photometry.load_photometry_archive(path).arrays["mjd"]) == 5


@pytest.mark.parametrize("second", ["table1/1.dat", "table1/01.dat"])
def test_duplicate_numeric_source_ids_are_rejected_before_parsing(tmp_path, second):
    path = make_archive(tmp_path, [("table1/1.dat", data_row()), (second, data_row())])
    for function in (photometry.photometry_layout, photometry.load_photometry_archive):
        with pytest.raises(ValueError, match="duplicate photometry source ID"):
            function(path)


@pytest.mark.parametrize(
    "filename", ["table1/9223372036854775808.dat", "table1/10000000000000000000000.dat"]
)
def test_source_ids_must_fit_int64(tmp_path, filename):
    path = make_archive(tmp_path, [(filename, data_row())])
    with pytest.raises(ValueError, match="int64"):
        photometry.load_photometry_archive(path)


@pytest.mark.parametrize(
    "filename",
    [
        "../escaped.dat",
        "/absolute.dat",
        "table1/../2.dat",
        "table1/nested/1.dat",
        "table1/1.txt",
        "other/1.dat",
    ],
)
def test_unsafe_or_unexpected_paths_never_write_files(tmp_path, filename, monkeypatch):
    destination = tmp_path / "work"
    destination.mkdir()
    monkeypatch.chdir(destination)
    path = make_archive(tmp_path, [(filename, data_row())])
    before = set(tmp_path.rglob("*"))
    with pytest.raises(ValueError, match="unsafe or unexpected"):
        photometry.load_photometry_archive(path)
    assert set(tmp_path.rglob("*")) == before


@pytest.mark.parametrize(
    "member_type", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CONTTYPE]
)
def test_links_and_nonregular_members_rejected(tmp_path, member_type):
    member = tarfile.TarInfo("table1/1.dat")
    member.type = member_type
    member.linkname = "../outside.dat"
    path = make_archive(tmp_path, [(member, b"")])
    with pytest.raises(ValueError, match="regular files"):
        photometry.photometry_layout(path)


def test_table_directory_member_is_accepted(tmp_path):
    directory = tarfile.TarInfo("table1/")
    directory.type = tarfile.DIRTYPE
    path = make_archive(tmp_path, [(directory, b""), ("table1/1.dat", data_row())])
    assert photometry.photometry_layout(path)["source_count"] == 1


@pytest.mark.parametrize(
    "row", [" ".join(["1"] * 16), " ".join(["1"] * 18), "bad " + " ".join(["1"] * 16)]
)
def test_malformed_rows_are_rejected(tmp_path, row):
    path = make_archive(tmp_path, [("table1/1.dat", row + "\n")])
    with pytest.raises(ValueError, match="17[- ]column|numeric row"):
        photometry.load_photometry_archive(path)


@pytest.mark.parametrize("payload", ["", "# no observed rows, only a sufficiently long comment\n"])
def test_empty_source_data_rejected(tmp_path, payload):
    path = make_archive(tmp_path, [("table1/1.dat", payload)])
    with pytest.raises(ValueError, match="data row"):
        photometry.load_photometry_archive(path)


def test_no_sources_rejected(tmp_path):
    path = make_archive(tmp_path, [("table1/0README", "metadata only")])
    with pytest.raises(ValueError, match="no source data"):
        photometry.photometry_layout(path)


def test_layout_does_not_parse_numeric_data_or_construct_arrays(tmp_path, monkeypatch):
    path = make_archive(tmp_path, [("table1/1.dat", "not numeric but enough bytes for one row\n")])

    def forbidden(*args, **kwargs):
        raise AssertionError("metadata inspection must not allocate numeric arrays")

    for name in ("asarray", "concatenate", "empty", "full", "zeros"):
        monkeypatch.setattr(np, name, forbidden)
    monkeypatch.setattr(photometry, "_read_rows", forbidden)
    layout = photometry.photometry_layout(path)
    assert layout["source_count"] == 1
    assert layout["rows_upper_bound"] >= 5
    assert layout["array_bytes_per_slot"] == 54


def test_on_disk_limit_precedes_tar_parsing(tmp_path, monkeypatch):
    path = make_archive(tmp_path, [("table1/1.dat", data_row())])
    monkeypatch.setattr(photometry, "MAX_ARCHIVE_BYTES", path.stat().st_size - 1)
    for function in (photometry.photometry_layout, photometry.load_photometry_archive):
        with pytest.raises(ValueError, match="on-disk byte limit"):
            function(path)


def test_member_count_is_bounded(tmp_path, monkeypatch):
    path = make_archive(tmp_path, [(f"table1/{index}.dat", data_row()) for index in range(3)])
    monkeypatch.setattr(photometry, "MAX_MEMBERS", 2)
    with pytest.raises(ValueError, match="member count"):
        photometry.photometry_layout(path)


def test_extended_tar_metadata_cannot_bypass_decompressed_size_guard(tmp_path, monkeypatch):
    path = make_archive(
        tmp_path, [("table1/1.dat", data_row())], pax_headers={"comment": "x" * 65536}
    )
    monkeypatch.setattr(photometry, "MAX_UNCOMPRESSED_BYTES", 32768)
    with pytest.raises(ValueError, match="uncompressed byte limit"):
        photometry.photometry_layout(path)


def test_row_size_is_bounded_before_float_parsing(tmp_path, monkeypatch):
    path = make_archive(tmp_path, [("table1/1.dat", data_row())])
    monkeypatch.setattr(photometry, "MAX_ROW_BYTES", 80)
    with pytest.raises(ValueError, match="row exceeds byte limit"):
        photometry.load_photometry_archive(path)


@pytest.mark.parametrize(
    "payload",
    [b"not gzip", b"\x1f\x8b\x08\x00", b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xffgarbage"],
)
def test_invalid_compression_rejected(tmp_path, payload):
    path = tmp_path / "broken.tar.gz"
    path.write_bytes(payload)
    with pytest.raises(ValueError, match="invalid or truncated"):
        photometry.photometry_layout(path)


def test_truncated_archive_rejected(tmp_path):
    path = make_archive(tmp_path, [("table1/1.dat", data_row() * 100)])
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    with pytest.raises(ValueError, match="invalid or truncated"):
        photometry.load_photometry_archive(path)


def test_optional_pinned_observations_have_documented_counts():
    path = Path("benchmark-results/inputs/sesar2010-table1.tar.gz")
    if not path.is_file():
        pytest.skip("observational archive is an external input; tests never download it")
    loaded = photometry.load_photometry_archive(path)
    assert loaded.metadata["sha256"] == photometry.PINNED_SHA256
    assert loaded.metadata["matches_pinned_archive"]
    summary = loaded.metadata["summary"]
    assert summary["sources"] == 483
    assert summary["raw_source_rows"] == 28449
    assert summary["slots"] == 142245
    assert summary["valid_slots"] == 136196
    assert summary["invalid_slots"] == 6049
    assert summary["valid_by_band"] == dict(
        zip(photometry.BANDS, [26906, 27161, 27607, 27463, 27059], strict=True)
    )
    assert summary["valid_groups_by_band"] == dict.fromkeys(photometry.BANDS, 483)
    assert summary["valid_source_band_groups"] == 2415
    assert summary["raw_rows_per_source_max"] == 136
    assert summary["valid_slots_per_source_band_max"] == 132
    assert summary["valid_slots_per_source_max"] == 645
    assert loaded.metadata["layout"]["file_bytes"] == 1221152
    assert loaded.metadata["layout"]["data_member_bytes"] == 4218984
