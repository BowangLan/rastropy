"""Original CCDProc reduction guide and observed Palomar LFC calibration work."""

import ast
import doctest
import hashlib
import io
import json
import logging
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

GUIDE = "ccdproc_reduction"
FRAME = "lfc_cosmicray"
CCD_CASES = {
    GUIDE: "Controlled CCDProc reduction guide, including both cosmic-ray methods",
    FRAME: "LFC deviation, gain, cosmic rays, row overscan and trimming",
}
MANUAL = "76abd091dbedbbeed0a494f37c260ae3890946bbc430f5ed76b138c969d4bb0e"
SLICE = "e88a90730f98a933ffdf46bec10eda008085ba2fd1d2061920f3b36ad5935e00"
BLOCKS = "154c387390195e90e5aa3fd6958006865e963b2c02879e2868bc61c4c2a3b023"
LFC = "d0322c84eeecb7f35485d0ef36b0cb87f2c2db5423bcec67f44f6d43048a41ab"
ROOT_SEED = 20261209143
LEGACY_SEED = 20261210
SHAPES = dict(smoke=(32, 64), medium=(512, 544), large=(1536, 1568), super=(4128, 2080))


def estimate(case, tier):
    if case == GUIDE:
        return 600, False
    if tier not in SHAPES:
        raise ValueError("one LFC exposure supports sizes up to super")
    h, w = SHAPES[tier]
    return 500 + 176 * h * w / 2**20, h > 512


def _pinned(path, length, digest, label):
    if path is None:
        raise ValueError(f"provide the pinned {label}")
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != length:
        raise ValueError(f"invalid {label} file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"unexpected {label} SHA-256")
    return raw


def _blocks(path):
    raw = _pinned(path, 21284, MANUAL, "--ccdproc-guide reduction_toolbox.rst")
    text = b"".join(raw.splitlines(keepends=True)[38:339])
    examples = doctest.DocTestParser().get_examples(text.decode("utf8"))
    code = "".join(ex.source for ex in examples).encode()
    if (
        hashlib.sha256(text).hexdigest() != SLICE
        or len(examples) != 31
        or hashlib.sha256(code).hexdigest() != BLOCKS
    ):
        raise ValueError("unexpected CCDProc guide selection")
    blocks = []
    for index, ex in enumerate(examples):
        (statement,) = ast.parse(ex.source).body
        target = None
        if isinstance(statement, ast.Assign):
            (target,) = statement.targets
            while isinstance(target, (ast.Attribute, ast.Subscript)):
                target = target.value
            target = target.id
        blocks.append((compile(ex.source, f"<ccdproc-{index}>", "exec"), target))
    return blocks


def _type(x):
    return f"{type(x).__module__}.{type(x).__qualname__}"


class _Outputs:
    """Retain exact bytes and selected live state, including overwritten assignments."""

    def __init__(self):
        self.values = {}
        self.meta = {}

    def array(self, label, a):
        import numpy as np

        if type(a) is not np.ndarray or a.dtype.kind not in "fibu":
            raise TypeError((label, type(a), a.dtype))
        self.values[label] = np.frombuffer(a.tobytes(), dtype="u1")
        self.meta[label] = [
            _type(a),
            a.dtype.str,
            a.shape,
            a.strides,
            a.flags.owndata,
            a.flags.writeable,
            a.flags.aligned,
        ]

    def frame(self, label, frame):
        err = frame.uncertainty
        self.meta[label] = [
            _type(frame),
            str(frame.unit),
            _type(frame.meta),
            list(frame.meta.items()),
            _type(frame.mask),
            _type(frame.wcs),
            _type(err),
            None
            if err is None
            else [str(err.unit), err.uncertainty_type, err.parent_nddata is frame],
        ]
        self.array(label + ".data", frame.data)
        if frame.mask is not None:
            self.array(label + ".mask", frame.mask)
        if err is not None:
            self.array(label + ".sigma", err.array)

    def finish(self):
        import numpy as np

        payload = json.dumps(self.meta, sort_keys=True, allow_nan=False).encode()
        self.values["state"] = np.frombuffer(payload, dtype="u1")
        return self.values


def _guide_run(blocks):
    import numpy as np
    from astropy.nddata import CCDData

    outputs = _Outputs()
    ns = {}
    states = []
    output, error, log = io.StringIO(), io.StringIO(), io.StringIO()
    handler = logging.StreamHandler(log)
    handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
    root = logging.getLogger()
    generators = []
    children = np.random.SeedSequence(ROOT_SEED).spawn(3)

    def seeded():
        rng = np.random.Generator(np.random.PCG64(children[len(generators)]))
        generators.append(rng)
        return rng

    def legacy(stage):
        kind, keys, position, cached, value = np.random.get_state()
        outputs.array(stage, keys)
        outputs.meta[stage + ".state"] = [kind, position, cached, value]

    previous = np.random.get_state()
    root.addHandler(handler)
    try:
        np.random.seed(LEGACY_SEED)
        legacy("mt_before")
        with (
            patch.object(np.random, "default_rng", seeded),
            redirect_stdout(output),
            redirect_stderr(error),
        ):
            for index, (code, target) in enumerate(blocks):
                exec(code, ns)
                states.append([list(ns), output.tell(), error.tell(), log.tell(), len(generators)])
                if target is not None:
                    label = f"{index:02}.{target}"
                    value = ns[target]
                    if isinstance(value, CCDData):
                        outputs.frame(label, value)
                    elif type(value) is np.ndarray:
                        outputs.array(label, value)
                    elif target == "poly_model":
                        outputs.array(label, value.parameters)
                    else:
                        raise TypeError(target)
        legacy("mt_after")
    finally:
        np.random.set_state(previous)
        root.removeHandler(handler)
        handler.close()
    if len(generators) != 3 or len(states) != 31:
        raise RuntimeError("incomplete CCDProc source or RNG history")
    outputs.meta["pcg64"] = [g.bit_generator.state for g in generators]
    outputs.meta["steps"] = states
    for name, stream in (("stdout", output), ("stderr", error), ("log", log)):
        outputs.values[name] = np.frombuffer(stream.getvalue().encode(), dtype="u1")
    # Record final sharing between raw arrays and CCDData data planes.
    planes = {}
    for name, value in ns.items():
        if isinstance(value, CCDData):
            planes[name] = value.data
        elif type(value) is np.ndarray:
            planes[name] = value
    outputs.meta["shared"] = [
        [i, j, planes[i] is planes[j]]
        for i in planes
        for j in planes
        if i < j and np.shares_memory(planes[i], planes[j])
    ]
    return outputs.finish()


def _frame_input(tier, path):
    from astropy.io import fits

    if tier not in SHAPES:
        raise ValueError("one LFC exposure supports sizes up to super")
    raw = _pinned(path, 17179200, LFC, "--image-fits ccd.043.0.fits")
    with fits.open(io.BytesIO(raw), memmap=False) as hdus:
        hdu = hdus[0]
        if (
            hdu.data.shape != SHAPES["super"]
            or hdu.header["GAIN"] != 1.1
            or hdu.header["DATASEC"] != "[1:2048,1:4128]"
            or hdu.header["BIASSEC"] != "[2049:2080,1:4127]"
        ):
            raise ValueError("unexpected LFC geometry")
        height, width = SHAPES[tier]
        values = hdu.data[:height, -width:].astype("f8", order="C", copy=True)
    values.flags.writeable = False
    return values


def _frame_run(a, single=False):
    import numpy as np

    root = logging.getLogger()
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
    root.addHandler(handler)
    try:
        outputs = _reduce(a, single)
    finally:
        root.removeHandler(handler)
        handler.close()
    outputs["log"] = np.frombuffer(log.getvalue().encode(), dtype="u1")
    return outputs


def _reduce(a, single):
    import ccdproc as cp
    import numpy as np
    from astropy import units as u
    from astropy.nddata import CCDData
    from scipy import ndimage

    source = CCDData(a, unit=u.adu)
    gain = 1.1 * u.electron / u.adu
    with_errors = cp.create_deviation(source, gain=gain, readnoise=5 * u.electron)
    corrected = cp.gain_correct(with_errors, gain)
    if single:
        # Isolate the gain from reusing the detection median in ordinary SciPy.
        image = corrected.data
        med = ndimage.median_filter(image, size=(11, 11))
        mask = ndimage.maximum_filter((image - med) / corrected.uncertainty.array > 5, 5)
        clean = corrected.copy()
        clean.data[mask] = med[mask]
        clean.mask = mask
    else:
        clean = cp.cosmicray_median(corrected, mbox=11, rbox=11, gbox=5)
    bias = cp.subtract_overscan(clean, overscan=clean[:, -32:], overscan_axis=1)
    final = cp.trim_image(bias[:, :-32])
    if not np.any(clean.mask) or final.shape != (len(a), a.shape[1] - 32):
        raise ValueError("unexpected LFC cleaning output")
    outputs = _Outputs()
    outputs.frame("clean", clean)
    outputs.frame("trim", final)
    return outputs.finish()


def build_ccd(case, tier, guide, image_fits):
    import ccdproc
    import scipy

    import rastropy as r

    from .workloads import Workload

    meta = dict(
        ccdproc=ccdproc.__version__,
        scipy=scipy.__version__,
        observations=case == FRAME,
        scope_inside_clock=True,
        project_votes=0,
        mbox=11,
        gbox=5,
        rbox=11,
    )
    controls = None
    if case == GUIDE:
        if tier != "medium" or image_fits is not None:
            raise ValueError(
                "the CCDProc guide uses a fixed medium fixture without external images"
            )
        blocks = _blocks(guide)
        h, w = 100, 232
        meta.update(
            guide_sha256=MANUAL,
            slice_sha256=SLICE,
            code_sha256=BLOCKS,
            blocks=len(blocks),
            root_seed=ROOT_SEED,
            legacy_seed=LEGACY_SEED,
        )

        def reference():
            return _guide_run(blocks)
    else:
        pixels = _frame_input(tier, image_fits)
        h, w = pixels.shape
        meta.update(
            frame_sha256=LFC,
            gain=1.1,
            readnoise=5.0,
            overscan_columns=32,
            selection="first rows and rightmost columns",
        )

        def reference():
            return _frame_run(pixels)

        controls = {"single_scipy": lambda: _frame_run(pixels, True)}
    meta["shape"] = [h, w]

    def candidate():
        with r.accelerate_ccdproc() as scope:
            out = reference()
        if scope.spatial_medians != 1 or not scope.restored:
            raise RuntimeError("expected one native CCDProc spatial median and restored bindings")
        return out

    return Workload(
        case,
        reference,
        candidate,
        h * w,
        rtol=0,
        atol=0,
        description=CCD_CASES[case],
        category="ccd-reduction",
        controls=controls,
        fixture_metadata=meta,
    )
