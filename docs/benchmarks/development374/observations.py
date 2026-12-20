"""Snapshot lazy state without accidentally triggering a header or data read."""

from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture, state_digest
from docs.benchmarks.development373.installed import array_state

FIELDS = (
    "_header_offset",
    "_data_offset",
    "_data_size",
    "_data_replaced",
    "_data_needs_rescale",
    "_new",
    "_output_checksum",
    "_checksum",
    "_checksum_valid",
    "_datasum",
    "_datasum_valid",
    "_do_not_scale_image_data",
    "_uint",
    "_scale_back",
    "_bzero",
    "_bscale",
    "_axes",
    "_bitpix",
    "_gcount",
    "_pcount",
    "_blank",
    "_orig_bitpix",
    "_orig_blank",
    "_orig_bzero",
    "_orig_bscale",
    "_modified",
)


def lazy(hdu, f):
    state = vars(hdu)
    raw = state.get("_header_str")
    h = state.get("_header")
    result = (
        type(hdu),
        tuple(state),
        state["_file"] is f,
        state.get("_buffer") is None,
        type(raw),
        raw,
        type(h),
        state_digest(h) if type(h) is fits.Header else None,
        "data" in state,
        hdu._data_loaded,
    )
    return result + tuple((k, type(state[k]), repr(state[k])) for k in FIELDS if k in state)


def cursor(f):
    if f is None:
        return None
    buffered = f._file
    raw = getattr(buffered, "raw", None)
    return (
        type(f),
        type(buffered),
        type(raw),
        f.closed,
        buffered.closed,
        f.tell() if not f.closed else None,
        raw.tell() if not f.closed and raw else None,
        f.mode,
        f.memmap,
        f.strict_memmap,
        f.size,
        f.compression,
    )


def trace(hdus):
    f = hdus._file
    return (
        type(hdus),
        tuple(vars(hdus)),
        tuple(hdus._open_kwargs.items()),
        hdus._read_all,
        hdus._in_read_next_hdu,
        hdus._resize,
        hdus._truncate,
        cursor(f),
        tuple(lazy(h, f) for h in list.__iter__(hdus)),
    )


def observe(path, *, index=0, access="full", **kwargs):
    out = []
    a = None
    with fits.open(path, **kwargs) as hdus:
        out.append(trace(hdus))
        if access == "walk":
            out.append(len(hdus))
            out.append(trace(hdus))
            for h in list.__iter__(hdus):
                out.append((h.name, h.ver, h.size, h.header.tostring()))
            out.append(trace(hdus))
        else:
            h = hdus[index]
            out.append(trace(hdus))
            if access == "full" and type(h) in (fits.ImageHDU, fits.PrimaryHDU):
                a = h.data
                out.append((None if a is None else array_state(a), trace(hdus)))
            if access != "delayed":
                header = h.header
                require(header is h.header, "header identity")
                out.extend([trace(hdus), header.tostring(), trace(hdus)])
    out.append(trace(hdus))
    if a is not None:
        out.append(array_state(a))
    if access == "delayed":
        out.append(state_digest(h.header))
        out.append(trace(hdus))
    return out


def compare(path, scope, **kwargs):
    stock = capture(lambda: observe(path, **kwargs))
    with scope():
        seen = capture(lambda: observe(path, **kwargs))
    require(stock == seen, (str(path), kwargs))
    return stock
