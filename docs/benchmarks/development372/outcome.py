"""Capture visible output and validate exact row types outside the timer."""

from docs.benchmarks.development275.schedule import require
from examples.fits_file_inventory import display, save_report, summaries


def action(task, source, target):
    if task == "save":
        return save_report(source, target)
    if task.startswith("display_"):
        return display(source)
    require(task.startswith("rows_"), "operation")
    return summaries(source)


def projection(task, result, stream, target):
    require(not stream.closed and stream.tell() == len(stream.getvalue()), "stream state")
    if task == "save":
        require(result is None and not stream.getvalue(), "file side effects")
        data = target.read_bytes()
        target.unlink()
        return data.decode("ascii")
    require(not target.exists(), "unexpected file")
    if task.startswith("display_"):
        require(result is None, "return")
        return stream.getvalue()
    require(type(result) is list and not stream.getvalue(), "list")
    require(len(set(map(id, result))) == len(result), "independent rows")
    for collection in result:
        require(type(collection) is list, "file")
        for row in collection:
            require(type(row) is tuple and len(row) == 8, "entry")
            dims = str if row[3] == "BinTableHDU" else tuple
            require(
                tuple(map(type, row)) == (int, str, int, str, int, dims, str, str), "summary field"
            )
            if dims is tuple:
                require(all(type(v) is int for v in row[5]), "image dimension")
    return result
