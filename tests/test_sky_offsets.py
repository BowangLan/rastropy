"""Exact differential checks for SkyCoord.spherical_offsets_to."""

import inspect
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import astropy
import astropy.coordinates as ac
import erfa
import numpy as np
import pytest
from astropy import units as u

import rastropy as rt
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local

EVENT = ("coordinates.SkyCoord.spherical_offsets_to", "rust", "sky offset frame")
pytestmark = pytest.mark.skipif(
    (astropy.__version__, np.__version__, erfa.__version__) != ("7.2.4", "2.5.5", "2.0.1.5")
    or not _native.short_stack_fp_supported(),
    reason="pinned geometry profile",
)


def angles(pair):
    def observe(v):
        return (
            type(v),
            v.dtype,
            v.shape,
            v.strides,
            v.flags.num,
            getattr(v, "unit", None),
            np.asarray(v).tobytes(),
        )

    a, b = pair
    assert type(pair) is tuple and not np.shares_memory(a, b)
    assert type(a) is type(b) is ac.Angle
    assert type(a.base) is ac.Longitude and type(b.base) is ac.Latitude
    assert a.base.wrap_angle == 180 * u.deg
    return [
        (observe(v), observe(v.base), observe(v.base.base), v.base.base.base is None) for v in pair
    ]


def cache(c):
    return [
        (
            k,
            type(rep),
            [
                (type(v), v.unit, v.shape, np.asarray(v).tobytes())
                for name in rep.components
                for v in [getattr(rep, name)]
            ],
        )
        for k, rep in c.cache["representation"].items()
    ]


def state(a, b):
    return (cache(a), cache(b), tuple(vars(a)), tuple(vars(b)))


def create(cls, frame, shape, dtype, unit, seed):
    gen = np.random.default_rng(seed)
    x = gen.uniform(0, 6.27, shape)
    y = gen.uniform(-1.55, 1.55, shape)
    if unit is u.deg:
        x, y = np.rad2deg(x), np.rad2deg(y)
    return cls(np.asarray(x, dtype), np.asarray(y, dtype), unit=unit, frame=frame)


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("shape", [(), (1,), (2, 7), (3, 5, 2), (257,), (8193,)])
@pytest.mark.parametrize("unit,dtype", [(u.deg, "f4"), (u.rad, "f4"), (u.deg, "f8"), (u.rad, "f8")])
@pytest.mark.parametrize("paired", [False, True])
def test_fixed_and_matched(frame, shape, dtype, unit, paired):
    def make(cls):
        return (
            create(cls, frame, shape if paired else (), dtype, unit, 431),
            create(cls, frame, shape, dtype, unit, 219),
        )

    a, b = make(ac.SkyCoord)
    baseline = angles(a.spherical_offsets_to(b))
    baseline_state = state(a, b)
    original = ac.SkyCoord.spherical_offsets_to
    for cls in (ac.SkyCoord, Local):
        a, b = make(cls)
        for value in (a.data.lon, a.data.lat, b.data.lon, b.data.lat):
            value.flags.writeable = False
        with rt.capture_dispatch() as seen:
            if cls is ac.SkyCoord:
                with rt.accelerate_geometry(workers=2):
                    assert inspect.signature(ac.SkyCoord.spherical_offsets_to) == inspect.signature(
                        original
                    )
                    result = a.spherical_offsets_to(tocoord=b)
            else:
                result = a.spherical_offsets_to(b)
        assert seen[EVENT] == 1
        assert angles(result) == baseline
        assert state(a, b) == baseline_state
        assert ac.SkyCoord.spherical_offsets_to is original
        for v in result:
            assert all(
                not np.shares_memory(v, x) for x in (a.data.lon, a.data.lat, b.data.lon, b.data.lat)
            )
            v[...] = 0 * u.deg
        assert state(a, b) == baseline_state


@pytest.mark.parametrize("workers", [1, 2, 8])
@pytest.mark.parametrize("paired", [False, True])
def test_threads_wrap_boundaries_and_mutation(workers, paired):
    x = np.resize(
        [
            0.0,
            -0.0,
            1e-15,
            1e-12,
            90.0,
            180.0,
            np.nextafter(180.0, 0.0),
            np.nextafter(180.0, 360.0),
            270.0,
            np.nextafter(360.0, 0.0),
        ],
        (131077,),
    )
    y = np.resize(
        [90.0, 0.0, -90.0, 63.75, -0.0, np.nextafter(90.0, 0.0), -2.0, 19.0, -35.0], x.shape
    )
    a = (
        ac.SkyCoord(np.roll(x, 3), np.roll(y, 5), unit="deg")
        if paired
        else ac.SkyCoord(0.0, 0.0, unit="deg")
    )
    b = ac.SkyCoord(x, y, unit="deg")
    original = ac.SkyCoord.spherical_offsets_to
    reference = angles(original(a, b))
    with rt.accelerate_geometry(workers=workers), rt.capture_dispatch() as seen:
        assert angles(a.spherical_offsets_to(b)) == reference
        b.data.lon[0] = 53.0 * u.deg
        b.cache.clear()
        new = a.spherical_offsets_to(b)
    assert seen[EVENT] == 2
    assert angles(new) == angles(original(a, b))


def outcome(a, b):
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        try:
            result = a.spherical_offsets_to(b)
        except Exception as exc:
            record = (type(exc), exc.args)
        else:
            record = tuple((type(x), x.unit, x.shape, x.dtype, x.value.tobytes()) for x in result)
    return record, [(w.category, str(w.message)) for w in captured]


@pytest.mark.parametrize(
    "kind",
    [
        "frame",
        "distance",
        "fk5",
        "motion",
        "obstime",
        "invalid",
        "incompatible",
        "broadcast",
        "empty",
        "four",
        "nan",
        "units",
        "strict",
        "disable",
        "backend",
        "thread",
        "alias",
        "kernel",
        "custom",
        "hook",
        "origin",
    ],
)
def test_reference_paths(kind, monkeypatch):
    from rastropy import _sky_offsets

    def coord(n):
        return create(ac.SkyCoord, "icrs", (n,), "f8", u.deg, 29)

    a, b = coord(7)[0], coord(8)
    a.spherical_offsets_to(b)
    if kind == "frame":
        b = ac.SkyCoord(0.0, 6.0, unit="deg", frame="galactic")
    if kind == "distance":
        b = ac.SkyCoord(1 * u.deg, 2 * u.deg, distance=3 * u.pc)
    if kind == "fk5":
        a, b = a.fk5, b.fk5
    if kind == "motion":
        b = ac.SkyCoord(
            1 * u.deg, 2 * u.deg, pm_ra_cosdec=3 * u.mas / u.yr, pm_dec=4 * u.mas / u.yr
        )
    if kind == "obstime":
        b = ac.SkyCoord(1.0, 2.0, unit="deg", obstime="J2000")
    if kind == "invalid":
        b = object()
    if kind == "incompatible":
        a = coord(3)
    if kind == "broadcast":
        a = coord(1)
    if kind == "empty":
        b = coord(0)
    if kind == "four":
        b = b.reshape(1, 2, 2, 2)
    if kind == "nan":
        b.data.lon[0] = np.nan * u.deg
    if kind == "units":
        b = ac.SkyCoord(1.0, 2.0, unit=(u.hourangle, u.deg))
    if kind == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if kind == "kernel":
        monkeypatch.setattr(_native, "sky_offsets", None)
    if kind == "custom":

        class Derived(ac.SkyCoord):
            pass

        b = Derived(b)
    if kind == "hook":
        monkeypatch.setattr(
            ac.SkyCoord,
            "transform_to",
            lambda *a, **kw: (_ for _ in ()).throw(ValueError("user hook")),
        )
    if kind == "origin":
        a = ac.SkyCoord(1 * u.deg, 2 * u.deg, distance=3 * u.pc)
    baseline = outcome(a, b)
    original = ac.SkyCoord.spherical_offsets_to
    with rt.capture_dispatch() as seen, rt.accelerate_geometry():
        if kind == "strict":
            with np.errstate(all="raise"):
                result = outcome(a, b)
        elif kind == "backend":
            with rt.use_backend("astropy"):
                result = outcome(a, b)
        elif kind == "alias":
            result = (
                tuple(
                    (type(x), x.unit, x.shape, x.dtype, x.value.tobytes()) for x in original(a, b)
                ),
                [],
            )
        elif kind == "thread":
            with ThreadPoolExecutor(1) as pool:
                result = pool.submit(copy_context().run, outcome, a, b).result()
        else:
            result = outcome(a, b)
    assert _sky_offsets._ORIGINAL is original is ac.SkyCoord.spherical_offsets_to
    assert result == baseline and seen[EVENT] == 0


def test_changed_graph_and_exception_restoration(monkeypatch):
    a, b = ac.SkyCoord(1.0, 2.0, unit="deg"), ac.SkyCoord(3.0, 4.0, unit="deg")
    expected = angles(a.spherical_offsets_to(b))
    edge = ac.frame_transform_graph.get_transform(ac.ICRS, type(a.skyoffset_frame())).transforms[0]
    original = ac.SkyCoord.spherical_offsets_to
    with (
        pytest.raises(RuntimeError, match="injected"),
        rt.accelerate_geometry(),
        rt.capture_dispatch() as seen,
    ):
        assert angles(a.spherical_offsets_to(b)) == expected

        def fail(*args):
            raise RuntimeError("injected")

        monkeypatch.setattr(edge, "matrix_func", fail)
        a.spherical_offsets_to(b)
    assert ac.SkyCoord.spherical_offsets_to is original and seen[EVENT] == 1


def test_first_call_registers_graph_in_fresh_interpreter():
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """
import astropy.coordinates as ac
import rastropy as rt
a=ac.SkyCoord(1.,2.,unit='deg')
b=ac.SkyCoord(3.,4.,unit='deg')
event=('coordinates.SkyCoord.spherical_offsets_to','rust','sky offset frame')
with rt.accelerate_geometry(), rt.capture_dispatch() as events:
    cold = a.spherical_offsets_to(b)
    assert not events[event]
    warm = a.spherical_offsets_to(b)
    assert events[event]==1
    assert all(x.value.tobytes()==y.value.tobytes() for x,y in zip(cold,warm))
""",
        ],
        check=True,
    )


def test_kernel_buffers_and_nonfinite():
    a = np.zeros(8)
    for rot in (np.zeros((4, 9)), np.zeros(9), np.zeros((2, 2))):
        with pytest.raises(ValueError, match="coordinate buffer"):
            _native.sky_offsets(a, a, rot, [1.0, 1.0], 1)
    for bad in (np.nan, np.inf, 361.0):
        b = a.copy()
        b[0] = bad
        assert _native.sky_offsets(b, a, np.eye(3), [1.0, 1.0], 1) is None
    with pytest.raises(ValueError, match="coordinate buffer"):
        _native.sky_offsets(a, a, np.eye(3), [1.0, 1.0], 9)


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("paired", [True, False])
@pytest.mark.parametrize("named", [True, False])
def test_existing_coordinates_preserve_info(frame, paired, named):
    def make():
        a = create(ac.SkyCoord, frame, (8193,) if paired else (), "f8", u.deg, 145)
        b = create(ac.SkyCoord, frame, (8193,), "f4", u.rad, 69)
        if named:
            a.info.name = "origin"
            b.info.name = "source"
            b.info.meta = {"bands": ["g", "r"]}
            b.info.description = "Matched positions"
        return a, b

    def snapshot(c):
        info = vars(c)["info"]
        parent = getattr(info, "_parent_ref", None)
        assert parent is None or parent() is c
        return (id(info), id(parent), tuple((k, id(v), repr(v)) for k, v in info._attrs.items()))

    def cases():
        a, b = make()
        local_a, local_b = Local(a), Local(b)
        return (a, b), (local_a, local_b), (a, local_b), (local_a, b)

    original = ac.SkyCoord.spherical_offsets_to
    for (ref, tgt), (first, second) in zip(cases(), cases(), strict=True):
        expected = angles(original(ref, tgt))
        before = snapshot(first), snapshot(second)
        with rt.capture_dispatch() as calls:
            if type(first) is ac.SkyCoord:
                with rt.accelerate_geometry(workers=2):
                    result = first.spherical_offsets_to(second)
            else:
                result = first.spherical_offsets_to(second)
        assert calls[EVENT] == 1
        assert angles(result) == expected
        assert before == (snapshot(first), snapshot(second))
        assert state(first, second) == state(ref, tgt)
        assert ac.SkyCoord.spherical_offsets_to is original


def test_unknown_instance_state_stays_on_reference():
    a, b = (
        create(ac.SkyCoord, "icrs", (), "f8", u.deg, 15),
        create(ac.SkyCoord, "icrs", (8,), "f8", u.deg, 54),
    )
    a.info.name = "origin"
    b.label = "extra"
    expected = outcome(a, b)
    with rt.accelerate_geometry(), rt.capture_dispatch() as calls:
        assert outcome(a, b) == expected
    assert calls[EVENT] == 0
    assert b.label == "extra" and "info" not in vars(b)
