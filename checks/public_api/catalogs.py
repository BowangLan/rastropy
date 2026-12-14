"""Local file, registration and state checks for the public source survey."""

import io
import logging
from pathlib import Path

import numpy as np
import pytest
from astropy import log
from astropy import units as u
from astropy.io import fits, registry
from astropy.table import QTable, Table

from .test_tail import data


def fits_case(key, fn, path):
    image = np.arange(12, dtype=np.int16).reshape(3, 4)
    if key.endswith("ColDefs"):
        cols = fn(
            [
                fits.Column(name="ra", format="D", unit="deg", array=np.arange(2.0)),
                fits.Column(name="id", format="J", array=np.arange(2)),
            ]
        )
        return (
            cols.names,
            cols.formats,
            cols.units,
            data(fits.BinTableHDU.from_columns(cols).data["id"]),
        )
    if key.endswith("Header.fromtextfile"):
        fits.Header({"FILTER": "r", "EXPTIME": 2.5}).totextfile(path, overwrite=True)
        header = fn(path)
        return type(header), header.tostring()
    if key.endswith("header.Header"):
        hdr = fn([("FILTER", "i"), ("EXPTIME", 2.5)])
        hdr["FILTER"] = "z"
        return hdr.tostring(), hdr["filter"]
    if key.endswith("._ascii_text_re.match"):

        def check(arg):
            match = fn(arg)
            return (match.span(), match.group()) if match else None

        return tuple(check(t) for t in ("", "r band", "alpha\n", "β"))
    if key.endswith("card.Undefined"):
        obj = fn()
        card = fits.Card("ASSUMED", obj)
        return type(obj), str(card), card.value is obj, obj is fn()
    if key.endswith("._ColumnFormat"):
        col = fn("4E")
        other = fn("bad-format")
        with pytest.raises(fits.verify.VerifyError) as exc:
            fn("???")
        return str(col), col.repeat, col.format, other.format, other.option, str(exc.value)
    if key.endswith("hdu.HDUList"):
        with fn([fits.PrimaryHDU(), fits.ImageHDU(image, name="SCI")]) as hdus:
            hdus.append(fits.ImageHDU(image + 1, name="ERR"))
            return len(hdus), hdus.index_of("sci"), data(hdus["ERR"].data)
    if key.endswith("fileobj_closed"):
        f = io.BytesIO()
        before = fn(f)
        f.close()
        return before, fn(f)
    if key.endswith("isfile"):
        with path.open("wb") as f:
            return fn(f), fn(io.BytesIO())
    if key.endswith("writeto"):
        buf = io.BytesIO()
        fn(buf, image, header=fits.Header({"OBJECT": "demo"}))
        return buf.getvalue(), data(image)
    if key.endswith("fitsopen"):
        buf = io.BytesIO()
        fits.writeto(buf, image)
        buf.seek(0)
        with fn(buf, memmap=False) as hdus:
            result = hdus[0].header.tostring(), data(hdus[0].data)
        return result, buf.closed
    raise AssertionError(key)


def registration(key, fn, path):
    if key.endswith("_readers.items"):
        items = list(fn())
        assert items
        return [(name, cls) for (name, cls), _ in items]
    if key.endswith("delay_doc_updates"):

        class Sample:
            pass

        private = registry.UnifiedIORegistry()
        with fn(Sample, registry=private):
            assert Sample in private._delayed_docs_classes
        return Sample not in private._delayed_docs_classes
    if key.endswith("identify_format"):
        name = str(path.with_suffix(".fits"))
        Table({"id": [1, 2]}).write(name, format="fits", overwrite=True)
        matches = fn("read", Table, name, None, (name,), {})
        assert "fits" in matches
        return matches
    text = "id,flux\n3,-0.22\n5,2.4\n"
    if key.endswith("read"):
        table = fn(Table, text, format="ascii.csv")
        return table.colnames, data(table["id"]), data(table["flux"])
    if key.endswith("write"):
        stream = io.StringIO()
        tab = Table({"id": [3, 5], "flux": [-0.22, 2.4]})
        fn(tab, stream, format="ascii.csv")
        return stream.getvalue(), data(tab["flux"])
    raise AssertionError(key)


def yaml_case(key, fn, patches):
    import yaml
    from astropy.io.misc.yaml import AstropyDumper, AstropyLoader

    tag = "!survey-probe"

    class Measurement:
        value = 2.5

    if key.endswith("add_multi_representer"):
        patches.setattr(
            AstropyDumper, "yaml_multi_representers", dict(AstropyDumper.yaml_multi_representers)
        )
        fn(Measurement, lambda d, obj: d.represent_scalar(tag, str(obj.value)))
        return yaml.dump(Measurement(), Dumper=AstropyDumper)
    if key.endswith("add_constructor"):
        patches.setattr(AstropyLoader, "yaml_constructors", dict(AstropyLoader.yaml_constructors))
        fn(tag, lambda loader, node: float(loader.construct_scalar(node)))
        return yaml.load(f"{tag} 2.5", Loader=AstropyLoader)
    raise AssertionError(key)


def utilities(key, fn, patches, path):
    if key.startswith("config."):
        from astropy.config import paths

        context = paths.set_temp_cache if key.endswith("cache_dir") else paths.set_temp_config
        with context(path.parent):
            result = Path(fn())
            assert result.is_dir()
            return result.relative_to(path.parent)
    if key.endswith("get_pkg_data_path"):
        result = Path(fn("core.py", package="astropy.time"))
        return result.name, result.is_file(), result.parent.name
    if key.endswith("deprecated_attribute"):

        class Visit:
            counts = fn("counts", "1.0", alternative="flux")
            flux = 7

        obj = Visit()
        before = obj.counts
        obj.counts = 9
        return before, obj.flux
    if key.endswith("MetaData"):

        class Exposure:
            meta = fn()

        obj, other = Exposure(), Exposure()
        initial = {"visits": [1]}
        obj.meta = initial
        obj.meta["visits"].append(2)
        return dict(obj.meta), dict(other.meta), initial
    if key.endswith("Masked"):
        result = fn(np.arange(5) * u.Jy, mask=[0, 1, 0, 1, 0])
        result[1] = 2 * u.Jy
        return (
            type(result),
            data(result.unmasked),
            data(result.mask),
            data(result.filled(-1 * u.Jy)),
        )
    if key.endswith("IERS_Auto"):
        instance = fn({"MJD": [59000, 59001] * u.d, "UT1_UTC": [0.2, 0.3] * u.s})
        return type(instance), instance.colnames, data(instance["UT1_UTC"])
    if key.endswith("IERS_Auto.open"):
        from astropy.utils.iers import IERS_Auto

        patches.setattr(IERS_Auto, "iers_table", None)
        tab = fn()
        return (
            type(tab),
            tab.colnames,
            len(tab),
            data(tab["MJD"][[0, -1]]),
            data(tab["UT1_UTC"][[0, -1]]),
            fn() is tab,
        )
    raise AssertionError(key)


def example(key, fn, patches, tmp_path):
    path = tmp_path / "demo"
    if key.startswith("io.fits."):
        return fits_case(key, fn, path)
    if key.startswith("io.registry."):
        return registration(key, fn, path)
    if key.startswith("io.misc.yaml."):
        return yaml_case(key, fn, patches)
    if key.endswith("parse_single_table"):
        stream = io.BytesIO()
        Table({"id": [1, 2], "flux": [-2.0, 3.0] * u.Jy}).write(stream, format="votable")
        stream.seek(0)
        tab = fn(stream).to_table()
        return tab.colnames, str(tab["flux"].unit), data(tab["flux"]), data(tab["id"])
    if key == "log.log":
        with log.log_to_list() as records:
            fn(logging.WARNING, "bad row %d", 5)
        return [(r.levelno, r.getMessage()) for r in records]
    if key == "table.QTable._repr_html_":
        tab = QTable({"name": ["a", "b"], "flux": [1, 2] * u.Jy})
        markup = fn(tab)
        assert "Jy" in markup
        return markup.replace(str(id(tab)), "ID")
    return utilities(key, fn, patches, path)
