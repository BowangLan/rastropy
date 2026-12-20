"""Check the catalog join, archive errors and normalized photometry without network access."""

import io

import pytest
from astropy.table import MaskedColumn, Table

from docs.benchmarks.infrared_survey import archive, normalize


def catalog(*keys):
    entries = ["# corrected version, 30-Jun-2026", "# 10.26093/cds/vizier.36950228"]
    entries.extend(["\t".join(archive.KEYS), "units", "types"])
    for k in keys:
        entries.append(f"{k}\tname {k}\t45.345\t-12.5\t58000\t57999\t58200\t57999\t58200\t18\t17")
    return ("\n".join(entries) + "\n").encode()


def test_sample(monkeypatch):
    monkeypatch.setattr(archive, "TOTAL", 2)
    data = catalog(19, 7)
    rows = archive.hosts(data)
    assert [r["ParentSamp"] for r in rows] == ["7", "19"]
    assert normalize.label_data(rows).splitlines()[1].startswith(b"7,name 7,45.345,-12.5,58000")
    uploaded = Table.read(io.BytesIO(archive.positions(rows)), format="ascii.ipac")
    assert uploaded.colnames == ["ra", "dec", "sample"]
    assert list(uploaded["sample"]) == [7, 19]
    for raw in (
        data.replace(b"corrected", b"original"),
        data.replace(b"58000", b"nan"),
        data.replace(b"-12.5", b"-91"),
        data.replace(b"58200", b"51000"),
        catalog(7),
        catalog("007", 7),
    ):
        with pytest.raises(ValueError):
            archive.hosts(raw)


@pytest.mark.parametrize("n", [1, 15, 16, 63, 64, 65, 127, 128, 129, 823])
def test_batch_coverage(n):
    sample = list(range(n))
    batches = list(archive.batches(sample))
    assert len(batches) == len({k for _, k, _ in batches})
    for table in archive.TABLES:
        groups = [rows for name, _, rows in batches if name == table]
        assert [v for group in groups for v in group] == sample
        assert groups[0] == sample[:64]
        assert all(0 < len(group) <= (16 if table == "neo" else 64) for group in groups[1:])


def archive_table(kind, **overwrite):
    fields = {
        "cntr_01": [1, 1],
        "dist_x": [1.0, 2.0],
        "ra_01": [45.345, 45.345],
        "dec_01": [-12.5, -12.5],
        "sample_01": [7, 7],
        "ra": [45.345, 45.345],
        "dec": [-12.5, -12.5],
        "mjd": [58110.1, 58100.2001252],
        "cc_flags": ["D000", "0000"],
    }
    if kind == "neo":
        fields.update(ph_qual=["UU", "AB"], qual_frame=[0, 10], qi_fact=[0.0, 1.0])
    else:
        fields.update(cntr_mf=[3127122701351000543] * 2)
    for band in ("w1", "w2"):
        suffix = "_ep" if kind == "all" else ""
        fields[band + "mpro" + suffix] = [14.8, 14.951]
        fields[band + "sigmpro" + suffix] = MaskedColumn([1.1, 0.01], mask=[True, False])
    fields.update(overwrite)
    out = io.StringIO()
    Table(fields).write(out, format="ascii.ipac")
    name = archive.TABLES[kind][0]
    return (f"\\RowsRetrieved = 2\n\\DATABASE = '{name}'\n" + out.getvalue()).encode()


@pytest.mark.parametrize("kind", ["all", "neo"])
def test_columns(kind, monkeypatch):
    monkeypatch.setattr(archive, "TOTAL", 1)
    group = archive.hosts(catalog(7))
    raw = archive_table(kind)
    retained = normalize.exposures(raw, kind, group)
    assert retained[0][:3] == (7, "58100.20012520", "2.000000")
    assert retained[0][3:8] == (
        (0, "00", "AB", 10, 1.0) if kind == "neo" else (3127122701351000543, "00", "--", 0, 0.0)
    )
    assert retained[0][8:] == ("14.951", "0.010", "14.951", "0.010")
    assert retained[1][8:] == ("14.800", "", "14.800", "")
    assert normalize.encode(retained).endswith(b",14.800,,14.800,\n")
    for bad in (
        b"service unavailable",
        raw[:-1],
        raw + b"incomplete\n",
        raw.replace(b"Retrieved = 2", b"Retrieved = 5"),
        archive_table(kind, cntr_01=[0, 1]),
        archive_table(kind, dist_x=[1.0, 2.000001]),
        archive_table(kind, sample_01=[7, 19]),
        archive_table(kind, dec_01=[-12.5, 12.5]),
    ):
        with pytest.raises(ValueError):
            normalize.exposures(bad, kind, group)


def test_refuse_bad_query_even_on_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "TOTAL", 1)
    (tmp_path / "695.tsv").write_bytes(catalog(7))
    (tmp_path / "all-00.tbl").write_bytes(archive_table("all"))
    attempted = []

    def incomplete(kind, rows):
        attempted.append((kind, rows[0]["ParentSamp"]))
        return b"request timed out\n"

    monkeypatch.setattr(archive, "fetch", incomplete)
    with pytest.raises(ValueError, match="Gator"):
        archive.download(tmp_path)
    assert attempted == [("neo", "7")]
    assert not (tmp_path / "neo-00.tbl").exists()
