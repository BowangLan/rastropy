"""Exercise every recorded name outside the frequency-selected sample."""

import warnings

import pytest
from astropy.utils import iers

import rastropy

from . import catalogs, frames, science
from .survey import coverage, ranking
from .test_tail import resolve

SELECTED = set(coverage()["names"])
REMAINING = sorted(row["target"][8:] for row in ranking() if row["target"] not in SELECTED)


@pytest.mark.parametrize("name", REMAINING)
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_remaining(name, backend, tmp_path, monkeypatch):
    def observe(root):
        with monkeypatch.context() as patches, iers.conf.set_temp("auto_download", False):
            fn = resolve(root, name)
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                family = name.split(".", 1)[0]
                if family in {"coordinates", "wcs", "visualization"}:
                    result = frames.example(name, fn, patches)
                elif family in {"io", "table", "log", "config", "utils"}:
                    result = catalogs.example(name, fn, patches, tmp_path)
                else:
                    result = science.example(name, fn)
                assert result is not None, name
                return result, [(w.category, str(w.message)) for w in seen]

    expected = observe("astropy")
    with rastropy.use_backend(backend):
        assert observe("rastropy") == expected
