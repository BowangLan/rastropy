"""Small, isolated deep-import smoke tests; no native build or large arrays."""

import os
import subprocess
import sys
import textwrap

import pytest
from rastropy_test_identity import (
    INITIAL_NATIVE_SHA256,
    PACKAGE_PARENT,
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

PRELUDE = r"""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import rastropy

package_root = Path(sys.argv[1]).resolve()
assert Path(rastropy.__file__).resolve() == package_root / '__init__.py'
from rastropy import _native
assert Path(_native.__file__).resolve().is_relative_to(package_root)
assert hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest() == sys.argv[2]

def metadata(module):
    return (module.__name__, module.__package__, module.__spec__,
            module.__loader__, module.__file__)

def identity_map(mapping):
    return {key: id(value) for key, value in mapping.items()}
"""


def run_script(body):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PACKAGE_PARENT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            PRELUDE + "\n" + textwrap.dedent(body),
            str(PACKAGE_ROOT),
            INITIAL_NATIVE_SHA256,
        ],
        cwd=PACKAGE_PARENT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not result.stderr, result.stderr
    return result.stdout


@pytest.mark.parametrize(
    "namespace,leaf,class_name",
    [("time", "core", "Time"), ("coordinates", "sky_coordinate", "SkyCoord")],
)
@pytest.mark.parametrize("order", ["reference_first", "parent_first", "deep_first", "star_first"])
def test_fresh_import_orders_share_one_existing_rastropy_class(namespace, leaf, class_name, order):
    run_script(f"""
        namespace = {namespace!r}
        leaf = {leaf!r}
        class_name = {class_name!r}
        parent_name = 'rastropy.' + namespace
        deep_name = parent_name + '.' + leaf
        reference_name = 'astropy.' + namespace
        order = {order!r}
        assert parent_name not in sys.modules
        assert deep_name not in sys.modules
        if order == 'reference_first':
            original = importlib.import_module(reference_name + '.' + leaf)
            original_metadata = metadata(original)
            deep = importlib.import_module(deep_name)
            assert metadata(original) == original_metadata
        elif order == 'parent_first':
            parent = importlib.import_module(parent_name)
            existing = getattr(parent, class_name)
            deep = importlib.import_module(deep_name)
            assert getattr(deep, class_name) is existing
        elif order == 'star_first':
            exports = {{}}
            exec('from ' + deep_name + ' import *', exports)
            deep = importlib.import_module(deep_name)
            assert exports[class_name] is getattr(deep, class_name)
        else:
            exports = {{}}
            exec('from ' + deep_name + ' import ' + class_name, exports)
            deep = importlib.import_module(deep_name)
            assert exports[class_name] is getattr(deep, class_name)
        parent = importlib.import_module(parent_name)
        reference = importlib.import_module(reference_name)
        original = importlib.import_module(reference_name + '.' + leaf)
        cls = getattr(parent, class_name)
        assert getattr(deep, class_name) is cls
        assert getattr(reference, class_name) is getattr(original, class_name)
        assert cls is not getattr(original, class_name)  # Existing cross-Astropy identity gap.
        assert issubclass(cls, getattr(original, class_name))
        assert cls.__module__ == parent_name
        assert cls.__bases__[0] is getattr(original, class_name)
        assert deep is not original
        assert deep.__name__ == deep_name
        assert deep.__spec__.name == deep_name
        assert Path(deep.__file__).resolve() == package_root / namespace / (leaf + '.py')
        assert sys.modules[reference_name + '.' + leaf] is original
        assert sys.modules[deep_name] is deep
        assert deep.__all__ == original.__all__
        assert set(dir(original)) <= set(dir(deep))
        for name in dir(original):
            if not (name.startswith('__') and name.endswith('__')) and name != class_name:
                assert getattr(deep, name) is getattr(original, name), name
        failures = []
        for module in (original, deep):
            try:
                getattr(module, '_rastropy_missing_deep_attribute')
            except AttributeError as error:
                failures.append((type(error), str(error)))
        assert len(failures) == 2 and failures[0] == failures[1]
        exports = {{}}
        exec('from ' + deep_name + ' import *', exports)
        for name in original.__all__:
            expected = cls if name == class_name else getattr(original, name)
            assert exports[name] is expected, name
        assert importlib.reload(deep) is deep
        assert getattr(deep, class_name) is cls
        assert getattr(reference, class_name) is getattr(original, class_name)
    """)


def test_deep_imports_do_not_change_reference_metadata_registries_or_classes():
    run_script("""
        import astropy.time as at
        import astropy.time.core as tc
        import astropy.time.formats as tf
        import astropy.coordinates as ac
        import astropy.coordinates.sky_coordinate as sc
        import astropy.coordinates.representation as representation
        from astropy.io.misc.yaml import AstropyDumper, AstropyLoader
        from astropy.io.registry.compat import default_registry
        import rastropy.time as rt
        import rastropy.coordinates as rc

        # Snapshot AFTER parent initialization: these shims must introduce zero
        # changes, independently of pre-existing parent subclass/YAML behavior.
        modules = [at, tc, tf, ac, sc, representation]
        before_metadata = {id(m): metadata(m) for m in modules}
        classes = (at.Time, at.TimeDelta, ac.SkyCoord, tc.TimeBase, sc.SkyCoordInfo)
        graph = ac.frame_transform_graph
        names = tuple(sorted(graph.get_names()))
        edges = {(source, target): id(transform)
                 for source, row in graph._graph.items()
                 for target, transform in row.items()}
        time_formats = identity_map(at.Time.FORMATS)
        delta_formats = identity_map(at.TimeDelta.FORMATS)
        representations = identity_map(representation.REPRESENTATION_CLASSES)
        differentials = identity_map(representation.DIFFERENTIAL_CLASSES)
        representers = identity_map(AstropyDumper.yaml_representers)
        constructors = identity_map(AstropyLoader.yaml_constructors)
        io_state = [identity_map(getattr(default_registry, name))
                    for name in ('_readers', '_writers', '_identifiers')]
        parent_classes = (rt.Time, rc.SkyCoord)

        dt = importlib.import_module('rastropy.time.core')
        dc = importlib.import_module('rastropy.coordinates.sky_coordinate')
        for module in (dt, dc):
            importlib.reload(module)
        assert (dt.Time, dc.SkyCoord) == parent_classes
        assert (at.Time, at.TimeDelta, ac.SkyCoord, tc.TimeBase, sc.SkyCoordInfo) == classes
        assert all(metadata(m) == before_metadata[id(m)] for m in modules)
        assert ac.frame_transform_graph is graph
        assert tuple(sorted(graph.get_names())) == names
        assert {(source, target): id(transform) for source, row in graph._graph.items()
                for target, transform in row.items()} == edges
        assert identity_map(at.Time.FORMATS) == time_formats
        assert identity_map(at.TimeDelta.FORMATS) == delta_formats
        assert identity_map(representation.REPRESENTATION_CLASSES) == representations
        assert identity_map(representation.DIFFERENTIAL_CLASSES) == differentials
        assert identity_map(AstropyDumper.yaml_representers) == representers
        assert identity_map(AstropyLoader.yaml_constructors) == constructors
        assert [identity_map(getattr(default_registry, name))
                for name in ('_readers', '_writers', '_identifiers')] == io_state
        assert dt.TimeBase is tc.TimeBase
        assert dt.TimeDelta is tc.TimeDelta
        assert dt._make_array is tc._make_array
        assert dc.SkyCoordInfo is sc.SkyCoordInfo
        assert dc.frame_transform_graph is graph
    """)


def test_tiny_time_pickle_yaml_ecsv_and_fallback_errors():
    run_script("""
        from io import StringIO
        import pickle
        import warnings
        import astropy.time as at
        from astropy.io.misc import yaml
        from astropy.table import QTable
        from rastropy import capture_dispatch
        from rastropy.time import Time as ParentTime
        from rastropy.time.core import Time

        values = ['2000-01-01T00:00:00', '2000-01-01T00:00:01']
        value = Time(values, format='isot', scale='utc', precision=3)
        reference = at.Time(values, format='isot', scale='utc', precision=3)
        with capture_dispatch() as dispatch:
            assert value.isot.tolist() == reference.isot.tolist()
            assert value.isot.tolist() == [item + '.000' for item in values]
        assert dispatch and all(row[1] == 'astropy' for row in dispatch)
        assert values == ['2000-01-01T00:00:00', '2000-01-01T00:00:01']
        assert (value.format, value.scale, value.precision) == ('isot', 'utc', 3)
        restored = pickle.loads(pickle.dumps(value))
        assert type(restored) is Time is ParentTime
        assert restored.isot.tolist() == value.isot.tolist()
        assert restored.jd1.tolist() == value.jd1.tolist()
        assert restored.jd2.tolist() == value.jd2.tolist()
        # Existing canonical serialization intentionally restores Astropy types.
        yaml_text = yaml.dump(value)
        assert '!astropy.time.Time' in yaml_text
        canonical = yaml.load(yaml_text)
        assert type(canonical) is at.Time
        assert canonical.isot.tolist() == reference.isot.tolist()
        table = QTable({'when': value})
        stream = StringIO()
        table.write(stream, format='ascii.ecsv')
        assert 'astropy.time.core.Time' in stream.getvalue()
        assert 'rastropy.time' not in stream.getvalue()
        parsed = QTable.read(stream.getvalue(), format='ascii.ecsv')
        assert type(parsed['when']) is at.Time
        assert parsed['when'].jd1.tolist() == value.jd1.tolist()
        assert parsed['when'].jd2.tolist() == value.jd2.tolist()
        for args, kwargs in [(('not-a-date',), {'format': 'isot'}),
                             ((2451545.0,), {'format': 'jd', 'scale': 'nonexistent'})]:
            failures = []
            for cls in (at.Time, Time):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    try:
                        cls(*args, **kwargs)
                    except Exception as error:
                        failures.append((type(error), str(error),
                                         [(w.category, str(w.message)) for w in caught]))
                    else:
                        raise AssertionError('expected failure')
            assert failures[0] == failures[1], failures
    """)


def test_tiny_skycoord_pickle_ecsv_fallback_and_errors():
    run_script("""
        from io import StringIO
        import pickle
        import warnings
        import astropy.coordinates as ac
        from astropy import units as u
        from astropy.table import QTable
        from rastropy import capture_dispatch
        from rastropy.coordinates import SkyCoord as ParentSkyCoord
        from rastropy.coordinates.sky_coordinate import SkyCoord

        value = SkyCoord([10, 20], [0, 10], unit='deg', frame='icrs')
        reference = ac.SkyCoord([10, 20], [0, 10], unit='deg', frame='icrs')
        with capture_dispatch() as dispatch:
            actual = value.separation(value[0])
        expected = reference.separation(reference[0])
        assert type(actual) is type(expected) and actual.unit is expected.unit
        assert actual.degree.tolist() == expected.degree.tolist()
        import numpy as np
        if np.__version__ == "2.5.5":
            assert dispatch == {('coordinates.SkyCoord.separation', 'rust', 'degree Vincenty'): 1}
        else:
            assert dispatch and all(row[1] == 'astropy' for row in dispatch)
        with rastropy.use_backend('astropy'), capture_dispatch() as fallback:
            original = value.separation(value[0])
        assert original.degree.tolist() == expected.degree.tolist()
        assert fallback and all(row[1] == 'astropy' for row in fallback)
        restored = pickle.loads(pickle.dumps(value))
        assert type(restored) is SkyCoord is ParentSkyCoord
        assert restored.ra.degree.tolist() == value.ra.degree.tolist()
        assert restored.dec.degree.tolist() == value.dec.degree.tolist()
        assert restored.frame.__class__ is ac.ICRS
        stream = StringIO()
        QTable({'where': value}).write(stream, format='ascii.ecsv')
        assert 'astropy.coordinates.sky_coordinate.SkyCoord' in stream.getvalue()
        assert 'rastropy.coordinates' not in stream.getvalue()
        parsed = QTable.read(stream.getvalue(), format='ascii.ecsv')
        assert type(parsed['where']) is ac.SkyCoord
        assert parsed['where'].ra.degree.tolist() == reference.ra.degree.tolist()
        assert parsed['where'].dec.degree.tolist() == reference.dec.degree.tolist()
        for args, kwargs in [((10, 91), {'unit': 'deg'}),
                             ((10 * u.deg, 0 * u.deg), {'frame': 'unknown-frame'})]:
            failures = []
            for cls in (ac.SkyCoord, SkyCoord):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    try:
                        cls(*args, **kwargs)
                    except Exception as error:
                        failures.append((type(error), str(error),
                                         [(w.category, str(w.message)) for w in caught]))
                    else:
                        raise AssertionError('expected failure')
            assert failures[0] == failures[1], failures
    """)
