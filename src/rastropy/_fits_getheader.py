"""Read selected FITS headers into independent, editable Astropy objects."""

import os
import stat
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path

from astropy.config import configuration
from astropy.io import fits
from astropy.io.fits import convenience, file, header
from astropy.io.fits.hdu import base, image, table
from astropy.io.fits.hdu.compressed import compressed

from . import _fits_getval as common
from . import _fits_image as cards
from . import _native
from ._config import record_dispatch

_ORIGINAL = common._GETHEADER
_ACTIVE = ContextVar("rastropy_fits_getheader", default=None)
_READER = getattr(_native, "fits_local_header", None)
_DEFAULTS = (
    ("enable_record_valued_keyword_cards", True),
    ("enable_uint", True),
    ("extension_name_case_sensitive", False),
    ("use_memmap", True),
)
_BINDINGS = tuple(
    (owner, name, vars(owner).get(name))
    for owner, names in (
        (convenience, ("_get_file_mode", "_stat_filename_or_fileobj")),
        (header, ("Header", "Card", "parse_header")),
        (header._BasicHeader, ("fromfile",)),
        (base._BaseHDU, ("readfrom", "_readfrom_internal")),
        (fits.HDUList, ("_readfrom", "__getitem__", "_read_next_hdu", "update_extend", "close")),
        (fits.PrimaryHDU, ("__init__",)),
        (fits.BinTableHDU, ("__init__",)),
        (fits.ImageHDU, ("__init__",)),
        (fits.CompImageHDU, ("match_header",)),
        (file._File, ("__init__",)),
    )
    for name in names
)


def _pinned():
    # The scalar-keyword path checks four other FITS sources and configuration.
    try:
        return all(
            sha256(Path(m.__file__).read_bytes()).hexdigest() == h
            for m, h in (
                (base, "397bbb9534a0e33f6b5a32c913fdb5b8f28d20d9fe5c5eca756e25718cda3336"),
                (image, "479132ca98d006eaf5b7b7a27a94a0f266febc0bb7c25f54eee7f7a7cce2c49c"),
                (table, "c2f9bec87edb412e96e07336caf28d74067aac96b08c2c408c5472762dcc4c83"),
                (file, "aad00e35a7eed3be86a59242876f259c16c889004f195ccf6a1799381e52be8b"),
                (compressed, "08405955de5c04f29db4e53434f6feb631454b6d6923598da6c2d2beffe5e3cf"),
            )
        )
    except (OSError, TypeError):
        return False


_SUPPORTED = (
    common._SUPPORTED
    and _READER is not None
    and _pinned()
    and all(
        getattr(getattr(method, "__func__", method), "__module__", "").startswith(
            "astropy.io.fits."
        )
        and not hasattr(getattr(method, "__func__", method), "__wrapped__")
        for _, _, method in _BINDINGS
    )
)


def _live(*, internal=None):
    if not (
        common._live()
        and fits.open is common._OPEN
        and fits.Card is cards.Card is header.Card
        and fits.Header is cards.Header is header.Header
        and getattr(_native, "fits_local_header", None) is _READER
        and cards._card_methods_live()
        and all(
            vars(owner).get(k)
            is (internal if k == "_readfrom_internal" and internal is not None else method)
            for owner, k, method in _BINDINGS
        )
    ):
        return False
    section = dict.get(configuration._cfgobjs["astropy"], "io.fits")
    return all(dict.get(section, name) is value for name, value in _DEFAULTS)


def _index(args, kwargs):
    if len(args) > 1 or len(kwargs) > 2:
        return None
    ext = args[0] if args else 0
    for k, v in kwargs.items():
        if type(k) is not str:
            return None
        if k == "ext" and not args:
            ext = v
        elif k != "do_not_scale_image_data" or v is not True:
            return None
    return ext if type(ext) is int and ext in (0, 1) else None


def _read(filename, ext):
    filename = common._local_path(filename)
    if filename is None:
        return None
    try:
        info = os.stat(filename)
        size = info.st_size
        if not stat.S_ISREG(info.st_mode) or size < 2880 or size % 2880:
            return None
        n = min(size, (ext + 1) * common._LIMIT)
        with open(filename, "rb", buffering=0) as f:
            raw = f.read(n)
        if len(raw) != n:
            return None
    except (OSError, ValueError, OverflowError):
        return None
    plan = _READER(raw, size, ext)
    if plan is None:
        return None
    kind, rows = plan
    result = cards._from_scanned(rows)
    # Astropy's HDUList.update_extend reads EXTEND. Its compressed-image
    # detection for a binary table touches the first XTENSION card. Match
    # the lazy field state using Astropy's own parser in both cases.
    if kind == 0:
        result["EXTEND"]
    elif kind == 2:
        result.cards[0].value
    return kind, result


@contextmanager
def scope():
    """Wrap module lookups within this scope. Existing aliases keep their bindings."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or fits.getheader is not _ORIGINAL
        or convenience.getheader is not _ORIGINAL
        or fits.conf.lazy_load_hdus is not True
        or fits.conf.strip_header_whitespace is not True
        or any(getattr(fits.conf, k) is not v for k, v in _DEFAULTS)
        or not _live()
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def getheader(filename, *args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and fits.getheader is convenience.getheader is getheader
            and (ext := _index(args, kwargs)) is not None
            and _live()
        ):
            picked = _read(filename, ext)
            if picked is not None:
                kind, result = picked
                record_dispatch(
                    "fits.getheader", "rust", ("primary", "image", "binary table")[kind]
                )
                return result
        record_dispatch("fits.getheader", "astropy", "outside local header domain")
        return _ORIGINAL(filename, *args, **kwargs)

    token = _ACTIVE.set(owner)
    binding = common._HEADER_SCOPE.set(getheader)
    try:
        fits.getheader = convenience.getheader = getheader
        yield
    finally:
        if fits.getheader is getheader:
            fits.getheader = _ORIGINAL
        if convenience.getheader is getheader:
            convenience.getheader = _ORIGINAL
        common._HEADER_SCOPE.reset(binding)
        _ACTIVE.reset(token)
