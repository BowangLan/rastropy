"""Exercise WCS-only copying with the reference copy protocol as oracle."""

import copy
import copyreg
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.coordinates import FK5, ICRS, Galactic
from astropy.nddata import Cutout2D
from astropy.wcs import WCS, Sip

import rastropy as rt
from rastropy import _frame_copy as bridge
from rastropy import _wcs_components as impl

pytestmark = pytest.mark.skipif(not bridge._SUPPORTED, reason="audited CPython/Astropy profile")
RUST = impl._RECORD
PYTHON = ("wcs.deepcopy", "python", "direct initialization")


def sky(kind="icrs", proj="TAN", warm=True):
    w = WCS(naxis=2)
    w.wcs.ctype = [
        *([f"GLON-{proj}", f"GLAT-{proj}"] if kind == "gal" else [f"RA---{proj}", f"DEC--{proj}"])
    ]
    if kind == "fk5":
        w.wcs.radesys = "FK5"
    w.wcs.crpix = [6.5, 8.5]
    w.wcs.cdelt = [-0.1, 0.1]
    w.wcs.crval = [45.0, -17.0]
    w.wcs.set()
    w.pixel_shape = (12, 16)
    if warm:
        w.pixel_to_world(6, 8)
    return w


def frame(w):
    return w._components_and_classes_cache[1][1]["celestial"][2]["frame"]


def book(memo):
    return (
        [(k if k != id(memo) else None, type(v)) for k, v in memo.items()],
        list(map(id, memo[id(memo)])),
    )


def pair(x, initial=None):
    left, right = dict(initial or {}), dict(initial or {})
    ref = copy.deepcopy(x, left)
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_copies():
        out = copy.deepcopy(x, right)
    assert book(left) == book(right)
    assert list(vars(out)) == list(vars(ref))
    assert out.to_header_string() == ref.to_header_string()
    coords = np.array([[0.0, 0.0], [4.5, 7.5], [11.0, 15.0]])
    assert out.all_pix2world(coords, 0).tobytes() == ref.all_pix2world(coords, 0).tobytes()
    return out, right, calls


@pytest.mark.parametrize("kind", ["icrs", "gal"])
@pytest.mark.parametrize("proj", ["TAN", "SIN", "CAR", "AIT"])
@pytest.mark.parametrize("warm", [True, False])
def test_ordinary_projection_and_cache(kind, proj, warm):
    w = sky(kind, proj, warm)
    w.pixel_bounds = [(0, 11), (0, 15)]
    w.extra = [w.wcs, w._naxis, w.pixel_bounds]
    if warm:
        w.extra.append(frame(w))
    x, memo, calls = pair(w)
    assert calls[RUST] == int(warm)
    assert calls[PYTHON] == 1
    assert x.extra[0] is x.wcs and x.extra[1] is x._naxis and x.extra[2] is x.pixel_bounds
    assert x._naxis is not w._naxis and x.wcs is not w.wcs
    if warm:
        f, original = frame(x), frame(w)
        assert f is not original and f is x.extra[3] is memo[id(original)]
        assert f.representation_info is not original.representation_info
        assert vars(f) is not memo[id(vars(original))]
        assert tuple(vars(f)) == tuple(vars(original))
        assert f.representation_info == original.representation_info
        assert x.world_axis_object_components[0] is w.world_axis_object_components[0]
        x.world_axis_object_components[0][2](x.pixel_to_world(6, 8))
        f.representation_info.clear()
        assert original.representation_info
    x.wcs.crpix[0] += 1
    x.pixel_bounds[0] = (3, 4)
    assert w.pixel_bounds[0] == (0, 11) and w.wcs.crpix[0] == 6.5


def test_shared_children_tuple_ownership_and_incoming_aliases():
    x = sky()
    source = frame(x)
    a = [1, "alpha", False, None, 0.0]
    immutable = ("C", 1, source.__class__)
    source.extra = [a, a, (a,), immutable, source.representation_info]
    y, memo, calls = pair(x)
    assert calls[RUST] == 1
    copied = frame(y).extra
    assert copied[0] is copied[1] is copied[2][0] is memo[id(a)]
    assert copied[0] is not a and copied[2] is not source.extra[2]
    assert copied[3] is immutable and id(immutable) not in memo
    assert copied[4] is frame(y).representation_info
    for obj in (source, a, source.extra[2], immutable, "alpha", source.__class__):
        _, _, calls = pair(x, {id(obj): obj})
        assert not calls[RUST]


@pytest.mark.parametrize("mode", ["array", "custom", "cycle", "too_deep", "wide", "second"])
def test_decline_leaves_memo_unchanged(mode):
    w = sky()
    f = frame(w)
    memo = {1: object()}
    keep = memo[id(memo)] = [w.wcs]
    if mode == "array":
        f.other = np.arange(6.0)[::2]
    elif mode == "custom":
        f.other = object()
    elif mode == "cycle":
        f.other = [f]
    elif mode == "too_deep":
        a = []
        for _ in range(20):
            a = [a]
        f.other = a
    elif mode == "wide":
        f.other = [0] * 2048
    else:
        f.other = Galactic()
    before = list(memo.items())
    assert impl._KERNEL(w._components_and_classes_cache, memo, impl._KINDS) is None
    assert list(memo.items()) == before and keep == [w.wcs]
    result, _, calls = pair(w)
    assert not calls[RUST]
    if mode == "cycle":
        assert frame(result).other[0] is frame(result)


@pytest.mark.parametrize("mode", ["frame", "reducer", "hook", "slotnames"])
def test_frame_hooks_and_class_cache(monkeypatch, mode):
    x = sky()
    f = frame(x)
    monkeypatch.delattr(ICRS, "__slotnames__", raising=False)
    seen = []

    def override(obj, memo):
        seen.append(obj)
        return obj

    if mode == "frame":
        monkeypatch.setattr(ICRS, "__deepcopy__", override, raising=False)
    elif mode == "reducer":
        monkeypatch.setitem(copyreg.dispatch_table, ICRS, lambda v: (ICRS, ()))
    elif mode == "hook":
        monkeypatch.setitem(copy._deepcopy_dispatch, ICRS, override)
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_copies():
        out = x.deepcopy()
    assert calls[RUST] == int(mode == "slotnames")
    if mode in ("hook", "frame"):
        assert seen == [f] and frame(out) is f
    if mode == "slotnames":
        assert vars(ICRS)["__slotnames__"] == []


def test_failure_runs_user_hook_once_and_preserves_partial_memo():
    seen = []

    class Bad:
        def __deepcopy__(self, memo):
            seen.append(book(memo))
            raise ValueError("user failure")

    x = sky()
    frame(x).after = Bad()
    saved = WCS.__deepcopy__
    for active in (False, True):
        with pytest.raises(ValueError, match="user failure"):
            with rt.accelerate_wcs_copies() if active else nullcontext():
                copy.deepcopy(x)
        assert WCS.__deepcopy__ is saved
    assert len(seen) == 2 and seen[0] == seen[1]


def test_ownership_restore_and_no_frame_registration(monkeypatch):
    w = sky()
    original = WCS.__deepcopy__

    def run():
        with rt.capture_dispatch() as log:
            w.deepcopy()
        return log[RUST]

    with rt.accelerate_wcs_copies(), rt.accelerate_wcs_copies():
        assert not any(t in copy._deepcopy_dispatch for t in (ICRS, Galactic))
        assert run() == 1 and Context().run(run) == 0
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(run).result()
        ctx = copy_context()
        with rt.use_backend("astropy"):
            assert run() == 0
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert run() == 0
    assert WCS.__deepcopy__ is original and ctx.run(run) == 0
    try:
        with rt.accelerate_wcs_copies():
            WCS.__deepcopy__ = lambda x, memo: x
        assert w.deepcopy() is w
    finally:
        WCS.__deepcopy__ = original


def test_nonstandard_pipeline_and_unpickled_wcs():
    w = sky()
    other = pickle.loads(pickle.dumps(w))
    distorted = w.deepcopy()
    a = np.zeros((3, 3))
    distorted.sip = Sip(a, a, None, None, distorted.wcs.crpix)
    for x in (distorted, other):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out, _, calls = pair(x)
        assert not calls and out.wcs is not x.wcs
    fk = sky("fk5")
    assert isinstance(frame(fk), FK5)
    assert not pair(fk)[2][RUST]


@pytest.mark.parametrize("pos", [(6, 7), (0, 1), (-3, -2), (70, 99)])
def test_cutout_and_failure(pos):
    image = np.arange(192).reshape(16, 12)
    w = sky()

    def observe():
        try:
            c = Cutout2D(image, pos, 7, wcs=w)
        except ValueError as e:
            return type(e), str(e)
        return c.wcs.to_header_string(), c.data.tobytes(), c.slices_original, c.slices_cutout

    expected = observe()
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_copies():
        assert observe() == expected
    assert calls[RUST] == int(pos[0] < 70)


@pytest.mark.parametrize("n", [4095, 4096, 4097])
def test_memo_limit(n):
    w = sky()
    memo = dict.fromkeys(range(n - 1))
    keep = memo[id(memo)] = []
    before = list(memo)
    result = impl._KERNEL(w._components_and_classes_cache, memo, impl._KINDS)
    if n > 4096:
        assert result is None and not keep and list(memo) == before
    else:
        assert result is not None and result[1] is ICRS
        assert keep[-1] is w._components_and_classes_cache


def test_key_collision_does_not_invoke_user_code_during_admission():
    class Key:
        def __hash__(self):
            return hash("representation_info")

        def __eq__(self, other):
            raise AssertionError("admission compared a user key")

    w = sky()
    attrs = vars(frame(w))
    del attrs["representation_info"]
    attrs[Key()] = True
    memo = {}
    memo[id(memo)] = []
    assert impl._KERNEL(w._components_and_classes_cache, memo, impl._KINDS) is None
    assert memo == {id(memo): []}


def test_preserves_caller_substitutions_for_instance_dict():
    w = sky()
    substituted = {"something": [1, 2, 3]}
    out, _, calls = pair(w, {id(vars(frame(w))): substituted})
    assert not calls[RUST]
    assert frame(out).something is substituted["something"]
