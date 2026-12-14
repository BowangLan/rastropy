"""Capture the original Kepler-69 notebook with IPython."""

import base64
import hashlib
import json
import time
import warnings
from pathlib import Path


def pin(path):
    path = Path(path).resolve()
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha)


NOTEBOOK_SHA = "bdf54f6554cbc0ecbe8edd35c71866c54f9d339ebc2dbbdf1cbeeb7bd03e42d4"
CELLS = (4, 8, 10, 11, 15, 17, 19, 23, 25, 27, 29, 32, 34, 36, 38, 39, 45)
THREADS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
)


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("x") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def warning_rows(rows):
    return [
        dict(
            category=w.category.__module__ + "." + w.category.__qualname__,
            message=str(w.message),
            filename=w.filename,
            lineno=w.lineno,
        )
        for w in rows
    ]


def clocks():
    return dict(
        wall_ns=time.perf_counter_ns(),
        process_ns=time.process_time_ns(),
        thread_ns=time.thread_time_ns(),
    )


def rich(value):
    if type(value) is bytes:
        return dict(bytes_base64=base64.b64encode(value).decode("ascii"))
    if type(value) is dict:
        return {key: rich(child) for key, child in value.items()}
    if type(value) in (list, tuple):
        return [rich(child) for child in value]
    assert value is None or type(value) in (str, int, float, bool)
    return value


def execute_and_save_cell(shell, store, output, ordinal, index, raw, capture_output, Snapshot):
    """All old cell fields live on disk; only four compact index fields escape.

    No GC, allocator trim, source/input change or IPython cache mutation occurs.
    """
    prefix = "cell-" + str(index).zfill(2)
    write(
        output / (prefix + "-started.json"),
        dict(
            ordinal=ordinal,
            notebook_cell=index,
            raw_source_sha256=hashlib.sha256(raw.encode()).hexdigest(),
            source=raw,
            original_source_unchanged=True,
        ),
    )
    with warnings.catch_warnings(record=True) as caught:
        with capture_output(stdout=True, stderr=True, display=True) as captured:
            begin = clocks()
            execution = shell.run_cell(
                raw,
                store_history=True,
                silent=False,
                shell_futures=True,
                cell_id=str(index),
            )
            end = clocks()
    assert execution.info.raw_cell == raw
    (output / (prefix + ".stdout")).write_bytes(captured.stdout.encode("utf8"))
    (output / (prefix + ".stderr")).write_bytes(captured.stderr.encode("utf8"))
    mime = [
        dict(
            data=rich(o.data),
            metadata=rich(o.metadata),
            transient=rich(o.transient),
            update=o.update,
        )
        for o in captured.outputs
    ]
    write(output / (prefix + "-display.json"), mime)
    snapshot = Snapshot(store).namespace(shell.user_ns)
    row = dict(
        ordinal=ordinal,
        notebook_cell=index,
        raw_source_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        clocks={k: end[k] - begin[k] for k in begin},
        clocks_are_diagnostic_not_qualified_performance=True,
        warnings=warning_rows(caught),
        execution_success=execution.success,
        error_before_exec=None
        if execution.error_before_exec is None
        else dict(
            type=type(execution.error_before_exec).__name__,
            message=str(execution.error_before_exec),
        ),
        error_in_exec=None
        if execution.error_in_exec is None
        else dict(
            type=type(execution.error_in_exec).__name__,
            message=str(execution.error_in_exec),
        ),
        snapshot=snapshot,
    )
    write(output / (prefix + ".json"), row)
    return dict(
        ordinal=ordinal,
        notebook_cell=index,
        record=pin(output / (prefix + ".json")),
        execution_success=execution.success,
    )
