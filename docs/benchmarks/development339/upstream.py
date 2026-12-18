"""Run the same upstream FITS cases with and without all three FITS scopes."""

import argparse
from contextlib import ExitStack
from pathlib import Path

import astropy
import pytest
from astropy.io.fits import Card, Header


def run(mode):
    folder = Path(astropy.__file__).parent / "io/fits/tests"
    tests = [str(folder / f"test_{name}.py") for name in ("header", "connect", "table")]
    before = Card.__getitem__, Header.copy, Header.fromstring
    with ExitStack() as stack:
        if mode == "scoped":
            import rastropy as rt

            calls = stack.enter_context(rt.capture_dispatch())
            for scope in (
                rt.accelerate_fits_cards,
                rt.accelerate_fits_header_copies,
                rt.accelerate_fits,
            ):
                stack.enter_context(scope())
        rc = pytest.main(
            [
                "-m",
                "not hugemem",
                "--disable-warnings",
                "--tb=short",
                "-q",
                "-c",
                "/dev/null",
                *tests,
            ]
        )
    if (Card.__getitem__, Header.copy, Header.fromstring) != before:
        raise RuntimeError("FITS methods were not restored")
    if mode == "scoped":
        print(calls)
        for operation in ("fits.Header.copy", "fits.Card.__getitem__"):
            if not any(k[:2] == (operation, "rust") and count > 0 for k, count in calls.items()):
                raise RuntimeError(f"No accelerated {operation}")
    return rc


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("stock", "scoped"))
    raise SystemExit(run(parser.parse_args().mode))
