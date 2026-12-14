"""Unique-key join fixtures and an independently matched NumPy control.

The control uses NumPy structured records/union/searchsorted for matching and
shares the existing Astropy-based output construction facade with the candidate.
It is not an independent table/metadata implementation. No network access occurs.
"""

from pathlib import Path

import numpy as np

JOIN_CASES = {
    "table_join_multi": "Synthetic unique signed source-ID/band outer join",
    "table_join_multi_u64": "Synthetic unique full-width uint64 source-ID/band outer join",
    "table_join_multi_eight": "Synthetic unique eight-key mixed integer/bool outer join",
    "ztf_object_join": (
        "Observed ZTF instrument-object positions joined to cadence/instrument metadata"
    ),
    "ztf_object_join_io": "Warm scalar-only Parquet read and observed ZTF instrument-object join",
    "table_join_multi_named": "Synthetic cross-release signed IDs/bands with different key names",
    "table_join_multi_named_u64": (
        "Synthetic cross-release uint64 IDs/bands with different key names"
    ),
}
CONTROL_LABEL = "numpy_records_searchsorted"
_SCALAR_NAMES = ("objectid", "filterid", "objra", "objdec", "nepochs", "fieldid", "rcid")
_NAMED_BASE = {
    "table_join_multi_named": "table_join_multi",
    "table_join_multi_named_u64": "table_join_multi_u64",
}
_RIGHT_NAMES = {"source_id": "catalog_id", "band": "filter"}


def key_records(table, keys):
    """Encode exact integer/bool fields without float promotion."""
    records = np.empty(
        len(table),
        dtype=[(f"k{i}", table[name].dtype.newbyteorder("=")) for i, name in enumerate(keys)],
    )
    for i, name in enumerate(keys):
        records[f"k{i}"] = np.asarray(table[name])
    return records


def preflight_unique(left, right, keys, *, right_keys=None):
    """Reject any duplicate complete key before a possible cartesian join."""
    if right_keys is None:
        right_keys = keys
    for label, table, names in (("left", left, keys), ("right", right, right_keys)):
        if not len(table):
            raise ValueError(f"join benchmark requires a nonempty {label} table")
        ordered = np.sort(key_records(table, names), kind="stable")
        if np.any(ordered[1:] == ordered[:-1]):
            raise ValueError(f"join benchmark requires unique complete keys in {label} input")


def numpy_record_join(left, right, keys, join_type="outer", *, right_keys=None):
    """Independent matching with a disclosed shared output-construction facade.

    Fixture admission has already checked complete-key uniqueness. Structured
    fields retain their signed/unsigned/bool widths; no ID is cast to float.
    """
    from rastropy.table import _construct_join

    paired = right_keys is not None
    lrec = key_records(left, keys)
    rrec = key_records(right, right_keys if paired else keys)
    lorder, rorder = np.argsort(lrec, kind="stable"), np.argsort(rrec, kind="stable")
    lsorted, rsorted = lrec[lorder], rrec[rorder]
    union = np.union1d(lsorted, rsorted)
    lp, rp = np.searchsorted(lsorted, union), np.searchsorted(rsorted, union)
    lsafe, rsafe = np.minimum(lp, len(left) - 1), np.minimum(rp, len(right) - 1)
    lfound, rfound = (
        (lp < len(left)) & (lsorted[lsafe] == union),
        (rp < len(right)) & (rsorted[rsafe] == union),
    )
    if join_type == "inner":
        include = lfound & rfound
    elif join_type == "left":
        include = lfound
    elif join_type == "right":
        include = rfound
    elif join_type == "outer":
        include = np.ones(len(union), dtype=bool)
    else:
        raise ValueError("unsupported NumPy join control mode")
    indexers = (
        np.where(lfound, lorder[lsafe], 0)[include],
        (~lfound)[include],
        np.where(rfound, rorder[rsafe], 0)[include],
        (~rfound)[include],
    )
    return _construct_join(
        left,
        right,
        [] if paired else list(keys),
        indexers,
        "{col_name}_{table_name}",
        ["1", "2"],
        "warn",
    )


def _synthetic_keys(logical, n, name):
    name = _NAMED_BASE.get(name, name)
    if name == "table_join_multi_eight":
        # The seven binary digits plus the quotient make the COMPLETE tuple
        # injective; individual fields repeat, and key order is significant.
        return {
            "source_id": logical // 128 - n // 256,
            "band": (logical % 2).astype(np.uint8),
            "signed8": ((logical // 2) % 2 - 1).astype(np.int8),
            "signed16": ((logical // 4) % 2 - 1).astype(np.int16),
            "unsigned16": ((logical // 8) % 2).astype(np.uint16),
            "signed32": ((logical // 16) % 2 - 1).astype(np.int32),
            "unsigned32": ((logical // 32) % 2).astype(np.uint32),
            "flag": ((logical // 64) % 2).astype(bool),
        }
    ids = logical // 5
    if name == "table_join_multi_u64":
        # Odd affine map is bijective modulo 2**64, including both halves of
        # the uint64 range. This is synthetic stress, not a survey ID model.
        ids = ids.astype(np.uint64) * np.uint64(6364136223846793005) + np.uint64(1 << 63)
    else:
        ids = ids - n // 10
    return {"source_id": ids, "band": (logical % 5).astype(np.uint8)}


def synthetic_join_tables(name, n, seed, table_class):
    if name not in JOIN_CASES or name.startswith("ztf_"):
        raise ValueError("unknown synthetic join fixture")
    if type(n) is not int or not 1 <= n < 2**61:
        raise ValueError("synthetic join rows must be an integer in [1, 2**61)")
    rng = np.random.default_rng(seed)
    left_rows = rng.permutation(n).astype(np.int64)
    right_rows = rng.permutation(n).astype(np.int64) + n // 2
    lc, rc = _synthetic_keys(left_rows, n, name), _synthetic_keys(right_rows, n, name)
    keys = list(lc)
    lc.update(left_row=left_rows, flux=rng.normal(100, 3, n))
    rc.update(right_row=right_rows, mjd=rng.uniform(55000, 60000, n))
    metadata = {
        "input": "synthetic unique-key catalogs",
        "case": name,
        "rows_per_side": n,
        "overlap_rows": n - n // 2,
        "integer_id_float_conversion": False,
    }
    left, right = table_class(lc, meta=metadata), table_class(rc, meta=metadata)
    left["flux"].unit, right["mjd"].unit = "Jy", "d"
    right_keys = None
    if name in _NAMED_BASE:
        right_keys = [_RIGHT_NAMES[key] for key in keys]
        for old, new in zip(keys, right_keys, strict=True):
            right.rename_column(old, new)
    preflight_unique(left, right, keys, right_keys=right_keys)
    return left, right, keys


def ztf_object_tables(path, row_groups, table_class):
    """Project only original scalar columns; never decode lightcurve lists.

    The established reader validates the complete schema/footer and resource
    bounds. Only scalar columns are decoded, and whole selected row groups stay
    in file order. Scalar dtypes are retained, including float32 sky positions.
    """
    from . import ztf

    pa, pq = ztf._arrow()
    with ztf._open_local(path) as stream:
        identity = ztf._snapshot(stream)
        footer_sha, footer_bytes = ztf._footer(stream, identity)
        with ztf._parquet(stream, pq) as source:
            layout = ztf._layout(source, pa, identity, footer_sha, footer_bytes, row_groups)
            if not layout["object_rows"]:
                raise ValueError("ZTF object join requires selected object rows")
            columns = {
                name: np.empty(layout["object_rows"], dtype=ztf._SCALAR_DTYPES[name])
                for name in _SCALAR_NAMES
            }
            position = 0
            for group in layout["groups"]:
                expected = group["object_rows"]
                stop = position + expected
                decoded = source.read_row_group(
                    group["row_group"], columns=list(_SCALAR_NAMES), use_threads=False
                )
                if decoded.num_rows != expected:
                    raise ValueError("ZTF scalar projection count differs from footer")
                for name in _SCALAR_NAMES:
                    array = decoded[name].combine_chunks()
                    columns[name][position:stop] = ztf._numpy(array, ztf._SCALAR_DTYPES[name], name)
                epochs = columns["nepochs"][position:stop]
                if int(epochs.sum(dtype=np.int64)) != group["raw_observations"]:
                    raise ValueError("ZTF decoded epoch total differs from footer observations")
                position = stop
                ztf._unchanged(stream, identity)
            if position != layout["object_rows"]:
                raise ValueError("ZTF scalar projection total differs from footer")
            ztf._unchanged(stream, identity)
    # A path-stat check complements descriptor checks. Full hashes are owned
    # by the coordinator/worker before setup and after sampling/RSS, not timed.
    current = Path(path).stat()
    if (
        current.st_dev,
        current.st_ino,
        current.st_size,
        current.st_mtime_ns,
        current.st_ctime_ns,
    ) != tuple(identity[k] for k in ("device", "inode", "bytes", "mtime_ns", "ctime_ns")):
        raise ValueError("ZTF input path changed during scalar projection")
    if np.any(columns["nepochs"] < 1) or np.any(columns["nepochs"] > ztf.MAX_EPOCHS_PER_OBJECT):
        raise ValueError("ZTF decoded epoch count is outside supported bounds")
    if (
        np.any(columns["objectid"] < 0)
        or np.any((columns["filterid"] < 1) | (columns["filterid"] > 3))
        or np.any(columns["fieldid"] < 1)
        or np.any((columns["rcid"] < 0) | (columns["rcid"] > 63))
    ):
        raise ValueError("ZTF decoded instrumental identifiers are outside supported bounds")
    # These are instrumental object/filter identifiers. Repeated sky sources
    # across filters/fields are not deduplicated or astrophysically matched.
    keys = ["objectid", "filterid"]
    selected = columns["nepochs"] >= 20
    metadata = {
        "input": "observed ZTF scalar instrumental-object catalog",
        "layout": layout,
        "object_rows": layout["object_rows"],
        "cadence_rows": int(selected.sum()),
        "selection": "nepochs >= 20; proposed cadence subset, not official quality policy",
        "identity": "instrumental object/filter; no stellar crossmatch or synthesized rows",
        "decoded_columns": list(_SCALAR_NAMES),
        "lightcurve_lists_decoded": False,
    }
    left = table_class(
        {name: columns[name] for name in ("objectid", "filterid", "objra", "objdec")},
        copy=False,
        meta=metadata,
    )
    right = table_class(
        {
            name: columns[name][selected]
            for name in ("objectid", "filterid", "nepochs", "fieldid", "rcid")
        },
        copy=False,
        meta=metadata,
    )
    for name in ("objra", "objdec"):
        left[name].unit = "deg"
    preflight_unique(left, right, keys)
    return left, right, keys


def build_join_workload(name, n, seed, ztf_parquet=None, ztf_row_groups=None):
    import astropy.table as a

    import rastropy as r
    import rastropy.table as rt

    from .workloads import Workload

    observed = name.startswith("ztf_")
    io_case = name.endswith("_io")
    paired = name in _NAMED_BASE
    if observed:
        if ztf_parquet is None:
            raise ValueError("observed ZTF cases require --ztf-parquet")
        tables = ztf_object_tables(ztf_parquet, ztf_row_groups, rt.Table)
        left, right, keys = tables
        description = (
            f"{JOIN_CASES[name]}; {len(left)} original object rows, {len(right)} cadence rows; "
            f"whole row groups={left.meta['layout']['row_groups']}; no lightcurve list decoding; "
            "instrument-object grain; no replication or stellar crossmatch"
        )
        join_type = "left"
    else:
        tables = synthetic_join_tables(name, n, seed, rt.Table)
        left, right, keys = tables
        description = (
            f"{JOIN_CASES[name]}; {n} rows/side, {n - n // 2} complete-tuple overlap; "
            "generated fixture, not observations; no integer ID promotion"
        )
        join_type = "outer"
    right_keys = [_RIGHT_NAMES[key] for key in keys] if paired else None
    elements = len(left)
    fixture_metadata = {
        "left_rows": len(left),
        "right_rows": len(right),
        "keys": list(keys),
        "key_dtypes": {key: left[key].dtype.str for key in keys},
        "join_type": join_type,
        "complete_keys_unique_per_side": True,
        "matching_control": "independent NumPy structured-record union/searchsorted",
        "construction_control": (
            "shared candidate facade adapting Astropy output/metadata construction"
        ),
        "input_grain": "instrumental object/filter" if observed else "synthetic complete key tuple",
        "io_inside_each_call": io_case,
        "full_input_hash_boundary": "coordinator and worker outside sampling/RSS calls",
    }
    if paired:
        fixture_metadata.update(
            keys_left=list(keys),
            keys_right=right_keys,
            construction_common_keys=[],
            control_preparation=(
                "primitive fixtures: NumPy control skips Astropy fake-key preparation"
            ),
        )
    if observed:
        fixture_metadata.update(left.meta)
        fixture_metadata["selection"] = (
            "nepochs >= 20; proposed cadence subset, not official quality policy"
        )
    else:
        fixture_metadata["overlap_rows"] = n - n // 2
    description += "; NumPy matching control shares Astropy output-construction facade"
    if io_case:
        tables = None
        left = right = None
        description += (
            "; each call includes warm scalar read, validation, table setup "
            "and uniqueness preflight"
        )
    else:
        description += "; fixture construction/uniqueness preflight excluded from timing"

    def call(backend, control=False):
        with r.use_backend(backend):
            current = (
                ztf_object_tables(ztf_parquet, ztf_row_groups, rt.Table) if io_case else tables
            )
            ltable, rtable, names = current
            if control:
                return numpy_record_join(ltable, rtable, names, join_type, right_keys=right_keys)
            function = a.join if backend == "astropy" else rt.join
            if paired:
                return function(
                    ltable, rtable, keys_left=names, keys_right=right_keys, join_type=join_type
                )
            return function(ltable, rtable, keys=names, join_type=join_type)

    return Workload(
        name,
        lambda: call("astropy"),
        lambda: call("auto"),
        elements,
        rtol=0.0,
        atol=0.0,
        description=description,
        category="catalog",
        controls={CONTROL_LABEL: lambda: call("astropy", control=True)},
        fixture_metadata=fixture_metadata,
    )
