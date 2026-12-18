"""Run the pinned offline observer with the same FITS scopes and optional plot counts."""

import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development215/notebook"))
import replay as original  # noqa: E402


def execute(output, installation, binning):
    if output.name not in ("previous", "current"):
        original.execute(output, installation, binning)
        return
    cell = original.execute_and_save_cell
    audit = output.parent.name == "round-00"
    entered = False
    with ExitStack() as stack:

        def observe(*args, **kwargs):
            nonlocal entered, calls, before
            if not entered:
                # original.execute has imported the installed wheel by now.
                from astropy.units.format import FITS, Generic

                import rastropy

                before = bindings(FITS, Generic)
                if audit:
                    calls = stack.enter_context(rastropy.capture_dispatch())
                stack.enter_context(rastropy.accelerate_unit_parsing())
                stack.enter_context(rastropy.accelerate_fits())
                stack.enter_context(rastropy.accelerate_fits_cards())
                if output.name == "current":
                    stack.enter_context(rastropy.accelerate_plot_legends())
                entered = True
            return cell(*args, **kwargs)

        calls = before = None
        original.execute_and_save_cell = observe
        try:
            original.execute(output, installation, binning)
        finally:
            original.execute_and_save_cell = cell
    from astropy.units.format import FITS, Generic

    assert entered and bindings(FITS, Generic) == before
    counts = {
        "|".join(k): v
        for k, v in (calls or {}).items()
        if k[0].startswith(("units.", "fits.", "Legend.", "Bbox."))
    }
    assert not audit or any("|rust|" in key for key in counts)
    if audit:
        assert counts["fits.Card.__getitem__|rust|scalar fields"] > 0
        if output.name == "current":
            assert counts["Legend._auto_legend_data|numpy|packed offsets"] > 0
            assert counts["Bbox.count_contains|rust|open rectangle"] > 0
    (output / "units.json").write_text(json.dumps(dict(restored=True, counts=counts)))


def bindings(*formats):
    from astropy.io.fits import Card, ColDefs, Header
    from matplotlib.legend import Legend
    from matplotlib.transforms import BboxBase

    return [
        Legend._auto_legend_data,
        BboxBase.count_contains,
        Card.__getitem__,
        Header.fromstring,
        ColDefs._init_from_table,
    ] + [(cls._do_parse, cls._did_you_mean_units) for cls in formats]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--installation", type=Path)
    parser.add_argument("--binning", action="store_true")
    args = parser.parse_args()
    if not args.child or not __debug__:
        raise ValueError("Run through the study driver with assertions enabled")
    execute(args.output, args.installation, args.binning)
