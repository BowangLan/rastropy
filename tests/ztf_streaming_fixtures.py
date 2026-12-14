"""Exact original small-fixture constructors, no test collection."""

import pytest

from benchmarks import ztf

pa = pytest.importorskip("pyarrow", reason="optional benchmark-data extra is not installed")
pq = pytest.importorskip("pyarrow.parquet")


def schema(**overrides):
    types = {
        "objectid": pa.int64(),
        "filterid": pa.int8(),
        "fieldid": pa.int16(),
        "rcid": pa.int8(),
        "objra": pa.float32(),
        "objdec": pa.float32(),
        "nepochs": pa.int64(),
        "lightcurve": pa.struct(
            [
                pa.field("hmjd", pa.list_(pa.float64())),
                pa.field("mag", pa.list_(pa.float32())),
                pa.field("magerr", pa.list_(pa.float32())),
                pa.field("clrcoeff", pa.list_(pa.float32())),
                pa.field("catflags", pa.list_(pa.int32())),
            ]
        ),
    }
    types.update(overrides)
    return pa.schema([pa.field(name, dtype) for name, dtype in types.items()])


def object_row(objectid=2**53 + 1, times=(1.5, 1.5, 2.5), **overrides):
    count = len(times)
    out = {
        "objectid": objectid,
        "filterid": 1,
        "fieldid": 200,
        "rcid": 3,
        "objra": 12.0,
        "objdec": -20.0,
        "nepochs": count,
        "lightcurve": {
            "hmjd": list(times),
            "mag": [-2.0 + i for i in range(count)],
            "magerr": [0.125] * count,
            "clrcoeff": [0.25] * count,
            "catflags": [0] * count,
        },
    }
    for key, value in overrides.items():
        if key in ztf._LEAF_DTYPES:
            out["lightcurve"][key] = value
        else:
            out[key] = value
    return out


def parquet(tmp_path, rows=None, file_schema=None, row_group_size=2, **options):
    if rows is None:
        rows = [
            object_row(),
            object_row(2**63 - 1, times=(3.5, 4.5), filterid=2),
            object_row(17, times=(5.5,)),
        ]
    table = pa.Table.from_pylist(rows, schema=schema() if file_schema is None else file_schema)
    path = tmp_path / "toy.parquet"
    pq.write_table(table, path, row_group_size=row_group_size, **options)
    return path
