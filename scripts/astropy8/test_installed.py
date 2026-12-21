"""Contract for the opt-in time-series wheel. Run against the installed package."""

import importlib
import re
import sys
from importlib import metadata
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.stats import bayesian_blocks
from astropy.stats.bayesian_blocks import Events, PointMeasures
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from rastropy import _profile
from rastropy import _timeseries_checks as checks
from rastropy.__main__ import SCOPES
from rastropy.stats import bayesian_blocks as fast


def test_installed_surface():
    assert metadata.version("rastropy") == rt.__version__ == "0.13.0+astropy8"
    assert checks.PREVIEW8 and rt.__astropy_version__ == astropy.__version__ == "8.0.3"
    assert Path(rt.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    assert set(rt.__all__) == set(astropy.__all__) | {
        "capture_dispatch",
        "use_backend",
        "accelerate_bayesian_blocks",
        "accelerate_transit_search",
    }
    assert set(SCOPES) == set(_profile._SCOPES.values()) == {"bayesian-blocks", "transit-search"}
    assert not any(_profile._environment()["issues"].values())
    assert checks.blocks_source_issue() is None


@pytest.mark.parametrize(
    "name",
    [
        "units",
        "table",
        "time",
        "timeseries",
        "timeseries.periodograms.bls.methods",
        "io.fits",
        "coordinates",
        "cosmology",
        "nddata",
        "convolution",
        "stats.bayesian_blocks",
        "stats.funcs",
    ],
)
def test_unmodified_modules(name):
    module = importlib.import_module("astropy." + name)
    old = module.__spec__, module.__name__, module.__package__
    assert importlib.import_module("rastropy." + name) is module
    assert old == (module.__spec__, module.__name__, module.__package__)
    assert rt.stats.bayesian_blocks is fast and astropy.stats.bayesian_blocks is bayesian_blocks


def test_unmodified_stats_exports():
    assert set(rt.stats.__all__) == set(astropy.stats.__all__)
    for name in astropy.stats.__all__:
        if name != "bayesian_blocks":
            assert getattr(rt.stats, name) is getattr(astropy.stats, name)


def test_documented_example(capsys):
    doc = Path(__file__).with_name("README.md").read_text()
    (code,) = re.findall(r"```python\n(.*?)```", doc, re.S)
    exec(compile(code, "README.md", "exec"), {})
    assert "'rust', 'measures'" in capsys.readouterr().out


def test_other_version_declines_even_if_compatible_with_full_build(monkeypatch):
    monkeypatch.setattr(astropy, "__version__", "7.2.4")
    assert set(_profile._environment()["issues"].values()) == {"requires Astropy 8.0.3"}
    t = np.arange(65.0)
    with rt.capture_dispatch(details=True) as trace:
        edges = fast(t)
    assert edges.tobytes() == bayesian_blocks(t).tobytes()
    assert trace == {("stats.bayesian_blocks", "astropy", "requires Astropy 8.0.3"): 1}


def test_wrong_gaussian_or_event_source_is_inactive(monkeypatch):
    monkeypatch.setattr(checks, "_BLOCKS8", "0" * 64)
    message = _profile._environment()["issues"]["bayesian-blocks"]
    assert "verified Astropy 8.0.3" in message
    assert _profile._environment()["issues"]["transit-search"] is None
    original = Events.fit, PointMeasures.fit
    t = np.arange(150.0)
    with rt.capture_dispatch(details=True) as trace, rt.accelerate_bayesian_blocks():
        assert original == (Events.fit, PointMeasures.fit)
        via_scope = bayesian_blocks(t)
        actual = fast(t)
        gauss = fast(t, np.sin(t), 1.0, fitness="measures")
    assert via_scope.tobytes() == actual.tobytes() == bayesian_blocks(t).tobytes()
    assert gauss.tobytes() == bayesian_blocks(t, np.sin(t), 1.0, fitness="measures").tobytes()
    assert original == (Events.fit, PointMeasures.fit)
    assert trace == {
        ("accelerate_bayesian_blocks", "inactive", message): 1,
        ("stats.bayesian_blocks", "astropy", message): 2,
    }


@pytest.mark.parametrize("changed", ["core", "methods", "binary"])
def test_bls_guard_restores_and_preserves_values(monkeypatch, changed):
    if changed != "binary":
        monkeypatch.setitem(checks._BLS_SOURCE8, changed, "0" * 64)
    elif checks.ARM64:
        monkeypatch.setitem(checks._ARM_BLS, sys.platform, "0" * 64)
    else:
        monkeypatch.setattr(checks, "_X86_BLS8", "0" * 64)
    message = _profile._environment()["issues"]["transit-search"]
    assert "verified Astropy 8.0.3" in message
    assert _profile._environment()["issues"]["bayesian-blocks"] is None
    t = np.random.default_rng(251).uniform(0, 10, 200)
    model = BoxLeastSquares(t, np.cos(t))
    periods = np.linspace(1, 3, 73)
    expected = model.power(periods, [0.1, 0.15])
    assert np.isfinite(expected.power).all()
    original = methods.bls_impl
    with rt.capture_dispatch(details=True) as trace, rt.accelerate_transit_search() as scope:
        actual = model.power(periods, [0.1, 0.15])
    assert scope.restored and methods.bls_impl is original
    assert (scope.accepted, scope.declined, scope.last_workers) == (0, 1, 0)
    assert trace == {("BoxLeastSquares.power", "astropy", message): 1}
    assert list(actual) == list(expected)
    for k, value in actual.items():
        if k == "objective":
            assert value == expected[k]
        else:
            assert value.tobytes() == expected[k].tobytes()
