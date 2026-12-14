"""Linear duplicate-key join fixtures and a separately sorted NumPy control.

All joins are admitted before reference execution: every complete-key group has
at most one row on one side, so the output has at most Nleft + Nright rows.
The control shares Astropy's Cython Cartesian indexer and the existing output
construction facade. Its structured-record rank sort is separate from Rust;
this is not a wholly independent table/metadata or join-indexer implementation.
"""

from pathlib import Path

import numpy as np

from .join_workloads import key_records

LINEAR_JOIN_CASES = {
    "table_join_linear": "Synthetic repeated signed source-ID/band to unique metadata outer join",
    "table_join_linear_named_u64": (
        "Synthetic repeated full-width uint64 IDs/bands to differently named unique metadata"
    ),
    "ztf_epoch_join": (
        "Observed quality-selected ZTF epochs left joined to original object metadata"
    ),
    "ztf_epoch_join_io": "Warm validated Parquet epoch/object preparation and observed left join",
}
CONTROL_LABEL = "numpy_structured_rank_quicksort"
_NAMED = "table_join_linear_named_u64"
_SCALAR_NAMES = ("objectid", "filterid", "objra", "objdec", "nepochs", "fieldid", "rcid")
_EPOCH_NAMES = (
    "objectid",
    "filterid",
    "object_row",
    "point_row",
    "hmjd",
    "mag",
    "magerr",
    "clrcoeff",
    "catflags",
)
_PREPARATION = (
    "NumPy complete structured keys -> unique inverse ranks -> one-field STRUCTURED "
    "uint64 argsort(kind='quicksort'); numeric uint64 argsort is not equivalent"
)


def control_runtime_unavailable_reason():
    """The structured tie-order/Cython control has an explicitly pinned oracle."""
    import astropy

    if (
        type(np.__version__) is not str
        or np.__version__ != "2.5.5"
        or type(astropy.__version__) is not str
        or astropy.__version__ != "7.2.4"
        or np.dtype(np.intp).itemsize != 8
    ):
        return (
            "linear join control requires admitted NumPy 2.5.5 / Astropy 7.2.4 with 64-bit np.intp"
        )
    return None


def linear_join_runtime_unavailable_reason():
    """Coordinator eligibility, before fixture preparation or allocation."""
    reason = control_runtime_unavailable_reason()
    if reason is not None:
        return reason
    import rastropy.table as rt

    supported = getattr(rt, "_ranked_duplicates_supported", None)
    if not callable(supported) or not supported():
        return "linear join benchmark requires the admitted ranked-duplicate native runtime"
    return None


def _require_control_runtime():
    reason = control_runtime_unavailable_reason()
    if reason is not None:
        raise RuntimeError(reason)


def _key_ranks(left, right, keys, right_keys=None):
    if not len(left) or not len(right):
        raise ValueError("linear join benchmark requires nonempty left and right inputs")
    if len(left) > np.iinfo(np.int32).max:
        raise ValueError("linear join benchmark left row count exceeds Cython indexer bounds")
    lrec = key_records(left, keys)
    rrec = key_records(right, keys if right_keys is None else right_keys)
    if lrec.dtype != rrec.dtype:
        raise ValueError("linear join benchmark requires identical paired key dtypes")
    _, inverse = np.unique(np.concatenate((lrec, rrec)), return_inverse=True)
    return inverse


def preflight_linear(left, right, keys, join_type="outer", *, right_keys=None, right_unique=False):
    """Independently bound output cardinality before a possible reference join.

    This is an allocation/admission check, not a performance measurement. No
    integer key or multiplicity is promoted to floating point.
    """
    if join_type not in {"inner", "outer", "left", "right"}:
        raise ValueError("unsupported linear join benchmark mode")
    ranks = _key_ranks(left, right, keys, right_keys)
    groups = int(ranks.max()) + 1
    lc = np.bincount(ranks[: len(left)], minlength=groups)
    rc = np.bincount(ranks[len(left) :], minlength=groups)
    if np.any((lc > 1) & (rc > 1)):
        raise ValueError("linear join benchmark rejects many-to-many complete keys")
    if right_unique and np.any(rc > 1):
        raise ValueError("linear join benchmark requires unique complete right keys")
    matched = (lc > 0) & (rc > 0)
    output = lc[matched] * rc[matched]
    count = int(output.sum(dtype=np.int64))
    if join_type in {"outer", "left"}:
        count += int(lc[rc == 0].sum(dtype=np.int64))
    if join_type in {"outer", "right"}:
        count += int(rc[lc == 0].sum(dtype=np.int64))
    if count > len(left) + len(right):
        raise ValueError("linear join output exceeds admitted linear bound")
    return {
        "groups": groups,
        "left_rows": len(left),
        "right_rows": len(right),
        "output_rows": count,
        "output_rows_upper_bound": len(left) + len(right),
        "matched_groups": int(matched.sum()),
        "unmatched_left_groups": int(np.count_nonzero((lc > 0) & (rc == 0))),
        "unmatched_right_groups": int(np.count_nonzero((rc > 0) & (lc == 0))),
        "left_max_multiplicity": int(lc.max()),
        "right_max_multiplicity": int(rc.max()),
        "left_repeated_groups": int(np.count_nonzero(lc > 1)),
        "right_repeated_groups": int(np.count_nonzero(rc > 1)),
        "every_group_min_multiplicity_le_one": True,
        "right_complete_keys_unique": bool(np.all(rc <= 1)),
        "integer_id_float_conversion": False,
    }


def _structured_rank_order(ranks):
    """Force NumPy's generic void quicksort, including its unstable tie order.

    This equivalence is pinned to the admitted NumPy 2.5.5 implementation.
    Numeric uint64 argsort dispatches differently and is forbidden here.
    """
    _require_control_runtime()
    records = np.empty(len(ranks), dtype=[("rank", "u8")])
    records["rank"] = ranks
    return np.argsort(records, order=["rank"], kind="quicksort")


def numpy_ranked_join(left, right, keys, join_type="outer", *, right_keys=None):
    """Separate NumPy sorting with shared original Cython indexing/construction.

    Fixture admission already checks complete-key linearity. Reuse the inverse
    ranks below for an O(N) safety check inside this control, avoiding a second
    unique/sort pass. Named fixtures pay original
    fake-key preparation exactly once; arbitrary metadata callbacks/finalizers
    are outside this benchmark's ordinary-column fixture domain.
    """
    _require_control_runtime()
    from astropy.table import operations

    from rastropy.table import _construct_join

    if join_type not in {"inner", "outer", "left", "right"}:
        raise ValueError("unsupported linear join benchmark mode")
    if right_keys is None:
        lsort, rsort, common = left, right, list(keys)
    else:
        lsort, rsort, common = operations._join_keys_left_right(
            left, right, None, list(keys), list(right_keys), None
        )
    ranks = _key_ranks(lsort, rsort, common)
    groups = int(ranks.max()) + 1
    left_counts = np.bincount(ranks[: len(left)], minlength=groups)
    right_counts = np.bincount(ranks[len(left) :], minlength=groups)
    if np.any((left_counts > 1) & (right_counts > 1)):
        raise ValueError("linear join benchmark rejects many-to-many complete keys")
    del left_counts, right_counts
    order = _structured_rank_order(ranks)
    sorted_ranks = ranks[order]
    boundaries = np.concatenate(
        (
            np.array([0], dtype=np.intp),
            np.flatnonzero(sorted_ranks[1:] != sorted_ranks[:-1]) + 1,
            np.array([len(order)], dtype=np.intp),
        )
    )
    # Preserve the reference primitive-fixture temporary lifetime: left fake
    # may be released before construction; right fake survives construction.
    lsort = None
    result = _construct_join(
        left,
        right,
        list(keys) if right_keys is None else [],
        None,
        "{col_name}_{table_name}",
        ["1", "2"],
        "warn",
        reference_sort=(boundaries, order, len(left), join_type),
    )
    rsort = None
    return result


def synthetic_linear_tables(name, n, seed, table_class):
    """n rows PER SIDE; four left visits/key, unique right instrumental keys."""
    from astropy.table import MaskedColumn

    if name not in {"table_join_linear", _NAMED}:
        raise ValueError("unknown synthetic linear join fixture")
    if type(n) is not int or not 1 <= n <= np.iinfo(np.int32).max:
        raise ValueError("synthetic linear join rows must be an integer in [1, 2**31-1]")
    rng = np.random.default_rng(seed)
    left_row = rng.permutation(n).astype(np.int64)
    right_row = rng.permutation(n).astype(np.int64)
    groups = (n + 3) // 4
    left_key, right_key = left_row // 4, right_row + groups // 2

    def columns(logical):
        ids = logical // 5
        if name == _NAMED:
            ids = ids.astype("u8") * np.uint64(6364136223846793005) + np.uint64(1 << 63)
        else:
            ids = ids - n // 40
        return {"source_id": ids, "band": (logical % 5).astype("u1")}

    lc, rc = columns(left_key), columns(right_key)
    lc["epoch_row"], rc["catalog_row"] = left_row, right_row
    metadata = {"input": "synthetic repeated-epoch/unique-metadata catalogs", "case": name}
    left, right = table_class(lc, meta=metadata), table_class(rc, meta=metadata)
    flux, error = rng.normal(100, 3, n).astype("f4"), rng.uniform(0.1, 1, n).astype("f4")
    flux.view("u4")[left_row % 37 == 0] = np.uint32(0x7FC12345)
    flux.view("u4")[left_row % 41 == 0] = np.uint32(0x80000000)
    left["flux"] = MaskedColumn(flux, mask=left_row % 17 == 0, unit="Jy")
    left["flux_error"] = MaskedColumn(error, mask=left_row % 19 == 0, unit="Jy")
    right["calibration"] = MaskedColumn(
        rng.normal(1, 0.01, n).astype("f4"), mask=right_row % 23 == 0, unit="Jy"
    )
    right_keys = None
    if name == _NAMED:
        right.rename_columns(["source_id", "band"], ["catalog_id", "filter"])
        right_keys = ["catalog_id", "filter"]
    keys = ["source_id", "band"]
    admission = preflight_linear(left, right, keys, right_keys=right_keys, right_unique=True)
    return left, right, keys, right_keys, admission


def _scalar_columns(path, row_groups):
    """Read all original object metadata in selected whole row groups, bounded."""
    from . import ztf

    pa, pq = ztf._arrow()
    with ztf._open_local(path) as stream:
        identity = ztf._snapshot(stream)
        footer_sha, footer_bytes = ztf._footer(stream, identity)
        with ztf._parquet(stream, pq) as source:
            layout = ztf._layout(source, pa, identity, footer_sha, footer_bytes, row_groups)
            if not layout["object_rows"]:
                raise ValueError("ZTF epoch join requires selected object rows")
            columns = {
                name: np.empty(layout["object_rows"], dtype=ztf._SCALAR_DTYPES[name])
                for name in _SCALAR_NAMES
            }
            position = 0
            for group in layout["groups"]:
                stop = position + group["object_rows"]
                decoded = source.read_row_group(
                    group["row_group"], columns=list(_SCALAR_NAMES), use_threads=False
                )
                if decoded.num_rows != stop - position:
                    raise ValueError("ZTF scalar projection count differs from footer")
                for name in _SCALAR_NAMES:
                    columns[name][position:stop] = ztf._numpy(
                        decoded[name].combine_chunks(), ztf._SCALAR_DTYPES[name], name
                    )
                if (
                    int(columns["nepochs"][position:stop].sum(dtype=np.int64))
                    != group["raw_observations"]
                ):
                    raise ValueError("ZTF decoded epoch total differs from footer observations")
                position = stop
                ztf._unchanged(stream, identity)
            if position != layout["object_rows"]:
                raise ValueError("ZTF scalar projection total differs from footer")
            ztf._unchanged(stream, identity)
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
    return columns, layout


def ztf_epoch_tables(path, row_groups, table_class, batch_objects=65536):
    """Actual selected epochs to ALL original scalar objects; no generated rows.

    Scalar projection and bounded list decoding use the same validated footer
    and descriptor identity. Full input hashes remain outside sampled calls in
    the established coordinator/worker guards. Quality selection is proposed,
    not official; original time scale/exposure IDs are not inferred.
    """
    from . import ztf

    scalar, layout = _scalar_columns(path, row_groups)
    keys = ["objectid", "filterid"]
    # All right objects must be unique, even those with no valid epochs.
    right = table_class(scalar, copy=False)
    records = key_records(right, keys)
    if len(np.unique(records)) != len(right):
        raise ValueError("ZTF epoch join requires unique complete right object keys")
    del records
    selected = {name: [] for name in _EPOCH_NAMES}
    raw = 0
    for batch in ztf.iter_ztf_batches(path, row_groups=row_groups, batch_objects=batch_objects):
        if batch.metadata["identity"] != layout["identity"]:
            raise ValueError("ZTF input identity changed between scalar and epoch reads")
        raw += len(batch.arrays["valid"])
        valid = batch.arrays["valid"]
        for name in _EPOCH_NAMES:
            selected[name].append(batch.arrays[name][valid])
    if raw != layout["raw_observations"]:
        raise ValueError("ZTF epoch read total differs from admitted footer")
    if not selected["hmjd"] or not sum(map(len, selected["hmjd"])):
        raise ValueError("ZTF epoch join requires quality-selected epochs")
    left = table_class(
        {name: np.concatenate(parts) for name, parts in selected.items()}, copy=False
    )
    left["hmjd"].unit = "d"
    left["hmjd"].description = "Heliocentric JD minus 2400000.5; time scale unspecified"
    for name in ("mag", "magerr"):
        left[name].unit = "mag"
    for name in ("objra", "objdec"):
        right[name].unit = "deg"
    metadata = {
        "input": "observed ZTF selected epochs to original instrumental-object metadata",
        "layout": layout,
        "raw_observations": raw,
        "batch_objects": batch_objects,
        "quality_selected_epochs": len(left),
        "original_object_rows": len(right),
        "selection": ztf.VALID_PREDICATE,
        "selection_status": "proposed candidate predicate, not official quality policy",
        "time_scale": None,
        "official_exposure_ids": False,
        "source_identity": "instrumental object/filter; no stellar crossmatch or deduplication",
        "scalar_columns_decoded": list(_SCALAR_NAMES),
        "epoch_columns_retained": list(_EPOCH_NAMES),
        "original_ordinals": "1-based file object_row and within-object point_row",
        "key_normalization": "none; original int64 objectid and int8 filterid on both sides",
        "raw_measurements_rewritten": False,
    }
    left.meta, right.meta = metadata.copy(), metadata.copy()
    admission = preflight_linear(left, right, keys, "left", right_unique=True)
    if admission["unmatched_left_groups"]:
        raise ValueError("selected ZTF epoch has no original object metadata")
    return left, right, keys, None, admission


def estimate_linear_join(case, rows_per_side, layout=None):
    """Conservative linear planning estimate; not an observed RSS guarantee.

    Allow simultaneous fixture keys/payloads, structured unique/rank/control
    temporaries, owned native buffers, and retained reference/candidate outputs.
    Selected observed epochs cannot exceed the footer's raw observation count.
    """
    if case not in LINEAR_JOIN_CASES:
        raise ValueError("unknown linear join benchmark")
    if case.startswith("ztf_"):
        if layout is None:
            raise ValueError("observed ZTF linear joins require admitted footer layout")
        left, right = layout["raw_observations"], layout["object_rows"]
        output = left  # unique metadata: LEFT output is exactly selected epochs
        scratch = (
            layout["max_flat_batch_bytes_upper_bound"]
            + layout["max_row_group_uncompressed_bytes"]
            + layout["max_row_group_objects"] * 128
        )
    else:
        if type(rows_per_side) is not int or not 1 <= rows_per_side <= np.iinfo(np.int32).max:
            raise ValueError("synthetic linear join rows must be an integer in [1, 2**31-1]")
        left = right = rows_per_side
        output = left + right
        scratch = 0
    # Counts and byte arithmetic use exact Python integers; no fixture is built.
    return 256 + ((left + right) * 192 + output * 96 + scratch) / 2**20


def build_linear_join_workload(
    name, n, seed, ztf_parquet=None, ztf_row_groups=None, ztf_batch_objects=65536
):
    import astropy.table as a

    import rastropy as r
    import rastropy.table as rt

    from .workloads import Workload

    observed, io_case = name.startswith("ztf_"), name.endswith("_io")
    if observed:
        if ztf_parquet is None:
            raise ValueError("observed ZTF cases require --ztf-parquet")
        tables = ztf_epoch_tables(ztf_parquet, ztf_row_groups, rt.Table, ztf_batch_objects)
        mode = "left"
    else:
        tables = synthetic_linear_tables(name, n, seed, rt.Table)
        mode = "outer"
    left, right, keys, right_keys, admission = tables
    fixture = {
        "left_rows": len(left),
        "right_rows": len(right),
        "total_input_rows": len(left) + len(right),
        "elements_definition": "left input rows + right input rows; synthetic n is rows PER SIDE",
        "keys": list(keys),
        "right_keys": list(keys if right_keys is None else right_keys),
        "key_dtypes": {key: left[key].dtype.str for key in keys},
        "join_type": mode,
        "linear_admission": admission,
        "input_grain": "instrumental object/filter epoch-to-object"
        if observed
        else "synthetic repeated complete key tuple",
        "matching_control": _PREPARATION,
        "indexer_control": "shared original Astropy Cython join_inner",
        "construction_control": "shared Astropy-based output-construction facade",
        "control_preparation": "original Astropy alias helper once"
        if right_keys is not None
        else "shared key names",
        "io_inside_each_call": io_case,
        "full_input_hash_boundary": (
            "existing coordinator/worker outside setup and sampling/RSS calls"
        ),
        "preflight_boundary": "inside every IO call"
        if io_case
        else "fixture setup excluded from calls",
        "dtype_policy": (
            "preserve integer key widths and raw float32 payloads; no float ID conversion"
        ),
        "control_safety_check": (
            "O(N) multiplicity guard reuses matching inverse ranks inside control"
        ),
    }
    if observed:
        fixture.update(left.meta)
    else:
        fixture.update(rows_per_side=n, visits_per_left_complete_key=4, generated=True)
    elements = len(left) + len(right)
    description = (
        f"{LINEAR_JOIN_CASES[name]}; left={len(left)}, right={len(right)}, "
        f"output={admission['output_rows']} <= {admission['output_rows_upper_bound']}; "
        "instrument-object grain, no stellar crossmatch or replication"
        if observed
        else f"{LINEAR_JOIN_CASES[name]}; {n} generated rows PER SIDE, four visits/left key; "
        f"output={admission['output_rows']} <= {admission['output_rows_upper_bound']}"
    )
    description += (
        "; NumPy structured quicksort control shares original Cython indexers "
        "and Astropy construction facade"
    )
    if io_case:
        tables = left = right = None
        description += (
            "; each call includes warm scalar/list reads, validation, selection, "
            "table setup and linearity preflight"
        )
    else:
        description += (
            "; preparation, quality selection and linearity preflight excluded from measured calls"
        )

    def call(backend, control=False):
        if control:
            _require_control_runtime()
        with r.use_backend(backend):
            current = (
                ztf_epoch_tables(ztf_parquet, ztf_row_groups, rt.Table, ztf_batch_objects)
                if io_case
                else tables
            )
            ltable, rtable, names, rnames, _admission = current
            if control:
                return numpy_ranked_join(ltable, rtable, names, mode, right_keys=rnames)
            function = a.join if backend == "astropy" else rt.join
            if rnames is not None:
                return function(ltable, rtable, keys_left=names, keys_right=rnames, join_type=mode)
            return function(ltable, rtable, keys=names, join_type=mode)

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
        fixture_metadata=fixture,
    )
