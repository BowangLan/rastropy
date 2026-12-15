"""The Parquet example should reproduce the five original Astropy statistics."""

import numpy as np
import pytest
from astropy.table import Table

from examples import ztf_catalog as example
from examples.visit_scatter import scatter
from rastropy import use_backend

pytest.importorskip("pyarrow")
from test_table_lightcurve import build  # noqa: E402


def test_parquet_example_matches_stock_and_writes_once(tmp_path, capsys):
    path = tmp_path / "tile.parquet"
    output = tmp_path / "observed.ecsv"
    build(path)
    with use_backend("astropy"):
        packed = example.read_lightcurves(path, minimum=20, limit=8, masked=True)
    expected = scatter(packed.to_table(unit="mag"))
    args = [str(path), "--limit", "8", "--output", str(output)]
    example.main(args)
    out = capsys.readouterr().out
    assert "2 objects from 301 visits" in out and "248 retained visits" in out
    observed = Table.read(output, format="ascii.ecsv")
    assert observed.colnames == expected.colnames
    for name in expected.colnames:
        a, b = observed[name], expected[name]
        assert a.dtype == b.dtype and a.unit == b.unit
        assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
        assert not np.ma.getmaskarray(b).any()
    before = output.read_bytes()
    with pytest.raises(OSError, match="already exists"):
        example.main(args)
    assert output.read_bytes() == before


def test_no_eligible_record(tmp_path, capsys):
    path = tmp_path / "tile.parquet"
    output = tmp_path / "absent.ecsv"
    build(path)
    with pytest.raises(ValueError, match="no light curves"):
        example.catalog(example.read_lightcurves(path, limit=0, minimum=20, masked=True))
    with pytest.raises(SystemExit) as exc:
        example.main([str(path), "--limit", "6", "--output", str(output)])
    assert exc.value.code == 2 and "no light curves" in capsys.readouterr().err
    assert not output.exists()
