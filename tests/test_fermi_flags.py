"""Check the runnable LAT example against the physical layout of FITS rows."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits

import rastropy
from examples import fermi_flags


@pytest.mark.parametrize("all_rejected", [False, True])
def test_fermi_selection_and_export(tmp_path, all_rejected):
    source = tmp_path / "input.fits"
    output = tmp_path / "selected.fits"
    # Build bytes from integers independently of Astropy's bit converters.
    n = 100_000
    rng = np.random.default_rng(288)
    dtype = np.dtype(">i4,>i4,>f8,>f4,>u4,>u4")
    raw = np.empty(n, dtype=dtype)
    raw["f0"] = 42
    raw["f1"] = rng.permutation(n)
    raw["f2"] = np.arange(n) + 0.5
    raw["f3"] = rng.uniform(5, 5000, n)
    for key in ("f4", "f5"):
        raw[key] = rng.integers(0, 2**32, n, dtype="u4")
    raw["f4"][:4] = [0x80, 0x80, 0x01000000, 0xFFFFFFFF]
    raw["f5"][:4] = [1, 0x80000000, 1, 0xFFFFFFFF]
    if all_rejected:
        raw["f4"] &= 0xFFFFFF7F
    mask = (raw["f4"] & 128 != 0) & (raw["f5"] & 1 != 0)
    expected = raw[mask]
    names = ["RUN_ID", "EVENT_ID", "TIME", "ENERGY", "EVENT_CLASS", "EVENT_TYPE"]
    forms = ["J", "J", "D", "E", "32X", "32X"]
    columns = [fits.Column(name=k, format=v) for k, v in zip(names, forms, strict=True)]
    fits.BinTableHDU.from_columns(columns, name="EVENTS", nrows=n).writeto(source)
    with source.open("r+b") as f:
        f.seek(5760)
        f.write(raw.tobytes())
    original = source.read_bytes()

    def run(scope):
        with warnings.catch_warnings(record=True) as seen, scope:
            warnings.simplefilter("always")
            events = fermi_flags.select(source)
            assert list(events) == names
            for index, name in enumerate(names):
                values = events[name]
                if index >= 4:
                    assert values.dtype == np.bool_ and values.shape == (len(expected), 32)
                    values = np.packbits(values, axis=1, bitorder="big")
                assert values.tobytes() == expected[f"f{index}"].tobytes()
            fermi_flags.write(events, output)
            payload = output.read_bytes()
            assert payload[5760 : 5760 + expected.nbytes] == expected.tobytes()
            assert not any(payload[5760 + expected.nbytes :])
            with pytest.raises(OSError) as failure:
                fermi_flags.write(events, output)
            assert output.read_bytes() == payload and source.read_bytes() == original
            output.unlink()
        return payload, failure.value.args, [(w.category, str(w.message)) for w in seen]

    stock = run(nullcontext())
    with rastropy.capture_dispatch() as calls:
        assert run(rastropy.accelerate_fits_bits()) == stock
    assert calls["fits.unpack_bits", "rust", "binary table X"] >= 2
    assert bool(calls["fits.pack_bits", "rust", "binary table X"]) == (not all_rejected)
