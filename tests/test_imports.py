"""Import contracts run in fresh interpreters so test order cannot hide collisions."""

import subprocess
import sys
import textwrap


def isolated(script):
    outcome = subprocess.run(
        [sys.executable, "-I", "-c", textwrap.dedent(script)],
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert outcome.returncode == 0, outcome.stdout + outcome.stderr


def test_root_star_import_surface():
    isolated("""
        import astropy
        import rastropy
        reference, actual = {}, {}
        exec("from astropy import *", reference)
        exec("from rastropy import *", actual)
        assert set(astropy.__all__) <= set(actual), set(astropy.__all__) - set(actual)
        assert actual["__bibtex__"] == reference["__bibtex__"]
        assert "importlib" not in actual
        for name in astropy.__all__:
            accelerated = {"stats", "cosmology", "convolution", "coordinates", "nddata",
                           "time", "table", "timeseries", "wcs", "__version__"}
            if name in accelerated:
                continue
            assert actual[name] is reference[name], name
        assert actual["stats"].sigma_clip is rastropy.stats.sigma_clip
        assert actual["nddata"] is rastropy.nddata
        assert actual["nddata"] is not reference["nddata"]
        for name in ("block_reduce", "block_replicate"):
            assert getattr(actual["nddata"], name) is getattr(rastropy.nddata.blocks, name)
            assert getattr(actual["nddata"], name) is not getattr(reference["nddata"], name)
        assert actual["nddata"].NDData is reference["nddata"].NDData
        assert actual["convolution"].convolve is rastropy.convolution.convolve
    """)


def test_extension_deep_aliases_and_class_registries_are_shared():
    isolated("""
        import importlib
        import sys
        import astropy.cosmology as cosmology
        from astropy.cosmology._src.core import _COSMOLOGY_CLASSES
        reference_flat = _COSMOLOGY_CLASSES["FlatwCDM"]
        import rastropy.cosmology
        for suffix in ["units.core", "io.registry.core", "io.fits.hdu.image",
                       "coordinates.representation.spherical", "wcs._wcs",
                       "cosmology._src.core"]:
            left = importlib.import_module("astropy." + suffix)
            before = (left.__spec__, left.__loader__, left.__name__, left.__package__)
            right = importlib.import_module("rastropy." + suffix)
            assert left is right, suffix
            assert (right.__spec__, right.__loader__, right.__name__, right.__package__) == before
            assert sys.modules["rastropy." + suffix] is left
        # Canonical implemented paths now expose local parent overrides while
        # every other attribute and the original module metadata stay shared.
        original_funcs = importlib.import_module("astropy.stats.funcs")
        before = (original_funcs.__spec__, original_funcs.__loader__, original_funcs.__name__)
        local_funcs = importlib.import_module("rastropy.stats.funcs")
        import rastropy.stats as local_stats
        assert local_funcs is not original_funcs
        assert local_funcs.__name__ == local_funcs.__spec__.name == "rastropy.stats.funcs"
        for name in vars(original_funcs):
            if name.startswith("__"):
                continue
            owner = (local_stats if name in {"mad_std", "median_absolute_deviation", "bootstrap"}
                     else original_funcs)
            assert getattr(local_funcs, name) is getattr(owner, name), name
        after = (original_funcs.__spec__, original_funcs.__loader__, original_funcs.__name__)
        assert after == before
        assert _COSMOLOGY_CLASSES["FlatwCDM"] is reference_flat
        assert reference_flat is cosmology.FlatwCDM
        from rastropy.wcs._wcs import Wcsprm
        from astropy.wcs._wcs import Wcsprm as ReferenceWcsprm
        assert Wcsprm is ReferenceWcsprm
    """)


def test_alias_reload_and_resource_metadata():
    isolated("""
        import importlib
        import importlib.resources
        import astropy.units as reference
        import rastropy.units as actual
        assert actual is reference
        assert importlib.reload(actual) is reference
        assert actual.__spec__.name == "astropy.units"
        for suffix in ["utils", "io.fits"]:
            assert (importlib.resources.files("rastropy." + suffix)
                    == importlib.resources.files("astropy." + suffix))
    """)


def test_reloading_compat_installs_one_finder_and_preserves_local_modules():
    isolated("""
        import importlib
        import sys
        import rastropy
        import rastropy._compat as compat
        import rastropy._native as native
        for _ in range(3):
            compat = importlib.reload(compat)
            compat.install_aliases()
            importlib.reload(rastropy)
        hooks = [f for f in sys.meta_path if getattr(f, "_rastropy_alias_finder", False)]
        assert len(hooks) == 1
        assert importlib.import_module("rastropy._native") is native
        assert native.__spec__.name == "rastropy._native"
        from rastropy.cosmology import FlatwCDM
        from astropy.cosmology import FlatwCDM as ReferenceFlatwCDM
        assert FlatwCDM is not ReferenceFlatwCDM
        assert issubclass(FlatwCDM, ReferenceFlatwCDM)
    """)


def test_missing_module_error_is_local_and_does_not_create_alias():
    isolated("""
        import importlib
        import sys
        import rastropy
        try:
            importlib.import_module("rastropy.units.rastropy_nonexistent")
        except ModuleNotFoundError as exc:
            assert exc.name == "rastropy.units.rastropy_nonexistent"
        else:
            raise AssertionError("missing module unexpectedly exists")
        assert "rastropy.units.rastropy_nonexistent" not in sys.modules
        assert "astropy.units.rastropy_nonexistent" not in sys.modules
    """)


def test_deep_import_does_not_overwrite_reference_function():
    isolated("""
        import importlib
        import astropy.stats as astats
        import astropy.visualization as avis
        import rastropy.stats as rstats
        import rastropy.visualization as rvis
        before = {"hist": avis.hist, "histogram": astats.histogram}
        local_histogram = rstats.histogram
        assert callable(before["hist"]) and callable(before["histogram"])
        assert rvis is avis
        assert callable(local_histogram) and local_histogram is not before["histogram"]
        for suffix in ["visualization.hist", "stats.histogram"]:
            actual = importlib.import_module("rastropy." + suffix)
            original = importlib.import_module("astropy." + suffix)
            if suffix == "visualization.hist":
                assert actual is original
            else:
                assert actual is not original
                assert actual.__name__ == actual.__spec__.name == "rastropy.stats.histogram"
                assert actual.histogram is local_histogram
                assert actual.calculate_bin_edges is rstats.calculate_bin_edges
                assert original.histogram is before["histogram"]
        assert avis.hist is before["hist"]
        assert rvis.hist is before["hist"]
        assert astats.histogram is before["histogram"]
        assert rstats.histogram is local_histogram
        assert callable(rstats.sigma_clip)
        assert rstats.sigma_clip.__module__ == "rastropy.stats"
    """)


def test_local_time_table_wcs_public_surface_and_reference_registries():
    isolated("""
        import importlib
        import astropy.time as atime
        import astropy.table as atable
        import astropy.wcs as awcs
        from astropy.time.formats import TimeISOT, TIME_FORMATS
        before = dict(TIME_FORMATS)
        import rastropy.time as rtime
        import rastropy.table as rtable
        import rastropy.wcs as rwcs
        local_modules = {"rastropy.time": {"core"},
                         "rastropy.table": {"table", "operations"},
                         "rastropy.wcs": {"wcs", "utils"}}
        for actual, reference, replaced in [
            (rtime, atime, {"Time"}),
            (rtable, atable, {"Table", "QTable", "hstack", "join", "unique", "vstack"}),
            (rwcs, awcs, {"WCS"}),
        ]:
            exported = getattr(reference, "__all__",
                               [n for n in dir(reference) if not n.startswith("_")])
            assert set(exported) <= set(actual.__all__)
            for name in exported:
                if name in local_modules[actual.__name__]:
                    local = importlib.import_module(actual.__name__ + "." + name)
                    original = importlib.import_module(reference.__name__ + "." + name)
                    assert getattr(actual, name) is local
                    assert getattr(reference, name) is original
                    assert local is not original
                elif name not in replaced:
                    assert getattr(actual, name) is getattr(reference, name), name
        assert issubclass(rtime.Time, atime.Time) and rtime.Time is not atime.Time
        assert issubclass(rtable.Table, atable.Table) and rtable.Table is not atable.Table
        assert issubclass(rtable.QTable, atable.QTable)
        assert issubclass(rtable.QTable, rtable.Table)
        assert issubclass(rwcs.WCS, awcs.WCS) and rwcs.WCS is not awcs.WCS
        assert dict(TIME_FORMATS) == before
        assert atime.Time.FORMATS["isot"] is TimeISOT
        for suffix in ["time.formats", "table.groups", "wcs._wcs"]:
            actual = importlib.import_module("rastropy." + suffix)
            assert actual is importlib.import_module("astropy." + suffix)
        assert importlib.import_module("rastropy.time.core").Time is rtime.Time
        assert importlib.import_module("rastropy.table.table").Table is rtable.Table
        assert importlib.import_module("rastropy.table.operations").join is rtable.join
        assert importlib.import_module("rastropy.table.operations").unique is rtable.unique
        assert importlib.import_module("rastropy.table.operations").vstack is rtable.vstack
        assert rtable.vstack.__wrapped__ is atable.vstack
        assert importlib.import_module("rastropy.table.operations").hstack is rtable.hstack
        assert rtable.hstack.__wrapped__ is atable.hstack
        assert importlib.import_module("rastropy.wcs.wcs").WCS is rwcs.WCS
        assert rwcs.utils.__all__ == awcs.utils.__all__
        assert rwcs.utils.pixel_to_pixel is not awcs.utils.pixel_to_pixel
        assert rwcs.utils.pixel_to_pixel.__wrapped__ is awcs.utils.pixel_to_pixel
        for name in awcs.utils.__all__:
            if name != "pixel_to_pixel":
                assert getattr(rwcs.utils, name) is getattr(awcs.utils, name), name
    """)
