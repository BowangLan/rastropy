"""Validate the optional spectroscopy inputs, controls and observer."""

import json
import sys
import warnings

import numpy as np
import pytest
from astropy.modeling import fitting

import rastropy as r
from benchmarks import run
from benchmarks import spectroscopy as spec
from benchmarks.workloads import build

native = pytest.mark.skipif(
    sys.platform != "linux" or np.__version__ != "2.5.5", reason="native fit profile"
)


def test_untrusted_source_cannot_run(tmp_path):
    source = tmp_path / "index.rst"
    output = tmp_path / "executed"
    payload = f"    >>> open({str(output)!r}, 'w').close()\n".encode()
    source.write_bytes(payload.ljust(7566))
    with pytest.raises(ValueError, match="SHA-256"):
        spec._statements(source)
    assert not output.exists()
    alias = tmp_path / "guide"
    alias.symlink_to(source)
    with pytest.raises(ValueError, match="invalid"):
        spec._statements(alias)
    with pytest.raises(ValueError, match="invalid"):
        spec._solar(source, "medium")
    with pytest.raises(ValueError, match="missing"):
        spec._statements(None)


def test_unsupported_selection():
    with pytest.raises(ValueError, match="specific"):
        build(spec.FIT, "medium", sdss_spectrum="x")
    with pytest.raises(ValueError, match="specific"):
        build(spec.GUIDE, "medium", solar_atlas="x")
    with pytest.raises(ValueError, match="fixed"):
        build(spec.JAC, "medium", rows=5)
    with pytest.raises(ValueError, match="one original"):
        run._estimate(spec.GUIDE, "large")
    with pytest.raises(ValueError, match="exceeds"):
        run._estimate(spec.FIT, "extreme")
    for tier, n in spec.SIZES.items():
        for name in (spec.FIT, spec.JAC):
            memory, expensive = run._estimate(name, tier)
            assert memory >= n * 320 / 2**20
            assert expensive is (n > 100000)


@native
@pytest.mark.parametrize("name", [spec.FIT, spec.JAC])
def test_numerical_workflows(name, monkeypatch):
    x = np.linspace(-1, 1, spec.SIZES["smoke"])
    y = 1 + 0.12 * x**2 + 0.04 * np.sin(100 * x)
    before = x.tobytes(), y.tobytes()
    monkeypatch.setattr(spec, "_solar", lambda path, tier: (x, y, {}))
    job = build(name, "smoke")
    base = fitting._NonLinearLSQFitter
    original = vars(base)["_wrap_deriv"]
    expected = job.reference()
    with r.capture_dispatch() as calls:
        run.assert_parity(job.candidate(), expected, 0, 0)
    run.assert_parity(job.controls["numpy"](), expected, 0, 0)
    count = 1
    if name == spec.FIT:
        state = json.loads(expected["state"].tobytes())
        count = state["solver"][1]
        assert count > 0 and state["warnings"][0][0] == "AstropyUserWarning"
        assert "residual" in expected and len(expected["jac"]) == 32 * len(x)
    assert calls == {("modeling.polynomial_fit", "rust", "polynomial Jacobian"): count}
    assert vars(base)["_wrap_deriv"] is original
    assert before == (x.tobytes(), y.tobytes())
    with r.use_backend("astropy"), pytest.raises(RuntimeError, match="dispatch"):
        job.candidate()


def test_control_restores_on_error():
    base = fitting._NonLinearLSQFitter
    slot = vars(base)["_wrap_deriv"]
    with pytest.raises(RuntimeError, match="unexpected NumPy"), spec._numpy_assembly():
        base._wrap_deriv(None, object(), None, None, None)
    assert vars(base)["_wrap_deriv"] is slot


@native
def test_real_specutils_api():
    pytest.importorskip("specutils")
    from astropy import units as u
    from specutils import SpectralRegion, Spectrum
    from specutils.analysis import equivalent_width
    from specutils.fitting import fit_generic_continuum

    axis = np.linspace(6200, 6900, 1024)
    flux = 1.04 + (axis - 6500) * 0.0001 - 0.4 * np.exp(-0.5 * ((axis - 6563) / 1.2) ** 2)
    spectrum = Spectrum(spectral_axis=axis * u.AA, flux=flux * u.Jy)

    def observe():
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            trend = fit_generic_continuum(spectrum)
            norm = spectrum / trend(spectrum.spectral_axis)
            ew = equivalent_width(norm, regions=SpectralRegion(6550 * u.AA, 6575 * u.AA))
        return (
            type(trend),
            trend.parameters.tobytes(),
            norm.flux.unit,
            norm.flux.value.tobytes(),
            ew.unit,
            ew.value.tobytes(),
            [(w.category, str(w.message)) for w in seen],
        )

    expected = observe()
    with r.accelerate_polynomial_fits() as s:
        assert observe() == expected
    assert s.restored and s.matrices and not s.fallbacks
    np.testing.assert_array_equal(spectrum.flux.value, flux)
