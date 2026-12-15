"""Untimed integration check on matching Palomar g and i flat and science crops."""

import json
import sys
import tempfile
import warnings
from contextlib import ExitStack
from pathlib import Path

import experiment as e
import numpy as np
from astropy.nddata import CCDData


def observe(frame):
    out = e.state(frame)
    out["nonfinite"] = int(np.count_nonzero(~np.isfinite(frame.data)))
    out["bad_pixels"] = int(np.count_nonzero(frame.mask))
    if frame.uncertainty is not None:
        out["nonfinite_error"] = int(np.count_nonzero(~np.isfinite(frame.uncertainty.array)))
    return out


def run(folder, install, role):
    e.iers.conf.auto_download = False
    e.astropy.log.setLevel("ERROR")
    hashes = json.loads((e.HERE.parent / "development236/inputs.json").read_bytes())["lfc"]
    assert len(hashes) == 14
    names = list(range(1, 7)) + [14, 15, 16, 17, 18, 19, 37, 43]
    files = {i: folder / f"ccd.{i:03d}.0.fits" for i in names}
    assert {path.name: e.sha(path) for path in files.values()} == hashes
    if role != "stock":
        import rastropy as lib
        from rastropy import _native

        assert Path(lib.__file__).resolve().is_relative_to(install.resolve())
        assert e.sha(_native.__file__) == e.NATIVE
    else:
        assert "rastropy" not in sys.modules
    observations = {}

    def load(n, typ, band=None):
        img = CCDData.read(files[n], unit="adu")
        assert img.header["IMAGETYP"] == typ and img.shape == (4128, 2080)
        assert img.header["BIASSEC"] == "[2049:2080,1:4127]"
        if band is not None:
            assert img.header["FILTER"] == band + "'"
        crop = img[1552:2576, 512:1536].copy()
        observations[f"input{n}"] = observe(crop)
        return crop

    def combine(frames, clip):
        return e.ccdproc.combine(
            frames,
            method="average",
            mem_limit=e.MEM,
            sigma_clip=clip,
            sigma_clip_low_thresh=2.0,
            sigma_clip_high_thresh=2.0,
        )

    paths = {}
    with tempfile.TemporaryDirectory() as tmp, warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with ExitStack() as context:
            if role != "stock":
                counts = context.enter_context(lib.capture_dispatch())
                if role == "integrated":
                    context.enter_context(lib.accelerate_fits())
                handle = context.enter_context(lib.accelerate_ccdproc())
            bias = combine([load(i, "BIAS") for i in range(1, 7)], True)
            observations["bias"] = observe(bias)
            for band, start, target in (("g", 14, 37), ("i", 17, 43)):
                corrected = []
                for n in range(start, start + 3):
                    flat = e.ccdproc.subtract_bias(load(n, "FLATFIELD", band), bias)
                    observations[f"corrected_flat{n}"] = observe(flat)
                    corrected.append(flat)
                response = combine(corrected, False)
                observations[band + "_response"] = observe(response)
                sci = e.ccdproc.subtract_bias(load(target, "OBJECT", band), bias)
                observations[band + "_science"] = observe(sci)
                product = e.ccdproc.flat_correct(sci, response)
                observations[band + "_product"] = observe(product)
                dest = Path(tmp) / f"vv124-{band}.fits"
                product.write(dest)
                paths[band] = dest
                del corrected, response, sci, product
        assert e.BASE == e.descriptors()
        serialized = {
            band: dict(
                sha256=e.sha(path), bytes=path.stat().st_size, reopened=observe(CCDData.read(path))
            )
            for band, path in paths.items()
        }
        stream = [[w.category.__module__, w.category.__name__, str(w.message)] for w in seen]
    assert {path.name: e.sha(path) for path in files.values()} == hashes
    if role == "stock":
        assert "rastropy" not in sys.modules
        routes = []
    else:
        assert handle.restored and handle.stacks == 1 and handle.combinations == 3
        routes = [[*k, n] for k, n in sorted(counts.items())]
    return dict(
        role=role,
        native=None if role == "stock" else e.NATIVE,
        dispatch=routes,
        inputs=hashes,
        observed=observations,
        serialized=serialized,
        warnings=stream,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sys.argv[3] in ("stock", "combine", "integrated")
    print(json.dumps(run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), indent=2))
