"""Offline Reproject M17 mosaics with original Astropy WCS bindings."""

import argparse
import gc
import hashlib
import io
import json
import resource
import sys
import tempfile
import textwrap
import time
import warnings
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

STUDY = Path(__file__).resolve().parents[1] / "docs/benchmarks/development269"
MANIFEST = "67a9c1190554a4848d82b926ef2906f4edc21c22c4ef8eb345da8a47ecd36fbd"
GUIDE = "39048e9a009ed195c09d63f42f8a3ef0ec84e904623418be1544a7ae9c64d4ab"
TIERS = {"medium": 2, "large": 4, "super": 8}
SEED = 20261215
PLOTS = ((257, 277), (284, 293))
ARMS = ("stock", "control", "reuse")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest():
    raw = (STUDY / "inputs.json").read_bytes()
    require(digest(raw) == MANIFEST, "input manifest changed")
    return json.loads(raw)


def check_bytes(data, info):
    require(len(data) == info["size"] and digest(data) == info["sha256"], info["url"])


def prepare(directory, download):
    directory.mkdir(exist_ok=True, parents=True)
    for name, info in manifest().items():
        path = directory / name
        require(not path.is_symlink(), "unexpected symbolic link")
        if download and not path.exists():
            if "body" in info:
                data = info["body"].encode("ascii")
            else:
                with urlopen(info["url"], timeout=90) as stream:
                    data = stream.read(info["size"] + 1)
            check_bytes(data, info)
            with path.open("xb") as out:
                out.write(data)
        check_bytes(path.read_bytes(), info)


def source_units(raw):
    # The complete upstream file is checked before parsing or compiling code.
    require(digest(raw) == GUIDE, "unrecognized Reproject guide")
    lines = raw.decode().splitlines(keepends=True)
    units = {}
    for line_no in range(17, 306):
        text = lines[line_no - 1].lstrip()
        if text.startswith(">>> "):
            units[line_no] = text[4:]
        elif text.startswith("... "):
            units[next(reversed(units))] += text[4:]
    for start, stop in PLOTS:
        units[start] = textwrap.dedent("".join(lines[start - 1 : stop]))
    require(len(units) == 29, "guide selection")
    require([k for k, v in units.items() if "+SKIP" in v] == [69, 107, 145], "skips")
    return dict(sorted(units.items()))


def service_response(sia, requests_seen):
    import requests
    import urllib3

    expected = manifest()["sia.xml"]["url"]

    def send(self, request, **kwargs):
        require(request.method == "GET" and request.url == expected, "unexpected SIA request")
        requests_seen.append(request.url)
        reply = requests.Response()
        reply.status_code = 200
        reply.request = request
        reply.url = expected
        reply.headers["Content-Type"] = "text/xml; charset=ISO-8859-1"
        reply.encoding = "ISO-8859-1"
        reply.raw = urllib3.response.HTTPResponse(
            body=io.BytesIO(sia), headers=reply.headers, status=200, preload_content=False
        )
        return reply

    return patch.object(requests.sessions.Session, "send", send)


def guide(units):
    import matplotlib as mpl
    import numpy as np
    from matplotlib import pyplot as plt

    ordinary = {}
    plot = {"np": np, "plt": plt}
    renders = {}
    steps = []
    passes = []
    for line, code in units.items():
        if "+SKIP" in code:
            continue
        is_plot = line in (257, 284)
        name = "mosaicking.rst"
        ns = plot if is_plot else ordinary
        start = time.perf_counter_ns()
        if is_plot:
            mpl.rc_file_defaults()
            mpl.rcParams.update(
                {
                    "figure.figsize": (8, 6),
                    "savefig.facecolor": "none",
                    "savefig.bbox": "tight",
                    "axes.labelsize": "large",
                    "figure.subplot.hspace": 0.5,
                    "svg.hashsalt": "m17",
                }
            )
        obj = compile("\n" * (line - 1) + code, name, "exec" if is_plot else "single")
        exec(obj, ns)
        if line in (222, 257, 302):
            passes.append(time.perf_counter_ns() - start)
        if line == 284:
            for fmt, dpi in (("png", 80), ("svg", 80), ("pdf", 200)):
                out = io.BytesIO()
                plt.savefig(out, format=fmt, dpi=dpi)
                renders[fmt] = out.getvalue()
        steps.append([line, sorted(k for k in ns if k != "__builtins__")])
    require(len(steps) == 26, "executed units")
    return ordinary, plot, steps, renders, passes


def pair(directory, n):
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from reproject import reproject_interp
    from reproject.mosaicking import find_optimal_celestial_wcs, reproject_and_coadd

    hdus = [fits.open(directory / f"{i}.fits.gz")[0] for i in range(n)]
    coord = SkyCoord.from_name("M17")
    wcs, shape = find_optimal_celestial_wcs(hdus, reference=coord)
    ns = dict(m17_hdus=hdus, wcs_out=wcs, shape_out=shape, coord=coord)
    passes = []
    for match, names in ((False, ("array", "footprint")), (True, ("array_bgmatch", "_"))):
        start = time.perf_counter_ns()
        ns[names[0]], ns[names[1]] = reproject_and_coadd(
            hdus, wcs, shape_out=shape, reproject_function=reproject_interp, match_background=match
        )
        passes.append(time.perf_counter_ns() - start)
    return ns, {}, [], {}, passes


def observe(result, output, errors, seen, requests_seen, n):
    import numpy as np

    ordinary, plot, steps, renders, _ = result
    arrays = {}
    tables = {}
    for label, ns in (("ordinary", ordinary), ("plot", plot)):
        if not ns:
            continue
        require(len(ns["m17_hdus"]) == n, "tile count")
        require(tuple(ns["shape_out"]) == ns["array"].shape, "shape")
        if "table" in ns:
            urls = [str(s) for s in ns["table"]["download"]]
            files = manifest()
            require(urls == [files[f"{i}.fits.gz"]["url"] for i in range(n)], "tile selection")
            tables[label] = [ns["table"].colnames, urls]
        for key in ("array", "array_bgmatch", "footprint", "_"):
            if key not in ns:
                continue
            a = ns[key]
            require(type(a) is np.ndarray and a.shape == ns["array"].shape, key)
            arrays[f"{label}.{key}"] = dict(
                shape=a.shape,
                dtype=a.dtype.str,
                strides=a.strides,
                writeable=a.flags.writeable,
                owned=a.flags.owndata,
                sha256=digest(np.ascontiguousarray(a).view("u1")),
                finite=int(np.isfinite(a).sum()),
                nbytes=a.nbytes,
            )
    keys = np.random.get_state()
    return dict(
        arrays=arrays,
        tables=tables,
        steps=steps,
        plot_sha256={k: digest(v) for k, v in renders.items()},
        stdout=output.getvalue(),
        stderr=errors.getvalue(),
        warnings=[[w.category.__module__, w.category.__name__, str(w.message)] for w in seen],
        requests=requests_seen,
        headers=[ns["wcs_out"].to_header_string() for ns in (ordinary, plot) if ns],
        coordinate=[ordinary["coord"].ra.deg.item(), ordinary["coord"].dec.deg.item()],
        rng=[keys[0], digest(keys[1]), *keys[2:]],
    )


def measure(directory, tier, arm):
    import matplotlib.pyplot as plt
    import numpy as np
    import pyvo.dal
    import reproject.mosaicking
    from astropy.config.paths import set_temp_cache
    from astropy.utils.data import conf, import_file_to_cache

    import rastropy as r
    from rastropy import _native
    from rastropy.wcs import _reuse

    require(pyvo.dal.imagesearch and reproject.mosaicking and _reuse, "imports")
    require(_native.build_info()["profile"] == "release", "release build required")
    n = TIERS[tier]
    units = source_units((directory / "guide.rst").read_bytes())
    sio = (directory / "sia.xml").read_bytes()
    seen_requests = []
    files = manifest()
    output, errors = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as root, set_temp_cache(root):
        for name, info in files.items():
            if name.endswith(".fits.gz") or name == "sesame.txt":
                import_file_to_cache(info["url"], directory / name)
        with (
            service_response(sio, seen_requests),
            conf.set_temp("allow_internet", False),
            warnings.catch_warnings(record=True) as seen,
            redirect_stdout(output),
            redirect_stderr(errors),
            r.capture_dispatch() as calls,
        ):
            warnings.simplefilter("always")
            np.random.seed(SEED)
            gc.collect()
            gc.disable()
            try:
                start = time.perf_counter_ns()
                with r.reuse_wcs_transforms() if arm == "reuse" else nullcontext() as scope:
                    result = guide(units) if tier == "super" else pair(directory, n)
                elapsed = time.perf_counter_ns() - start
            finally:
                gc.enable()
        require(len(seen_requests) == (2 if tier == "super" else 0), "request count")
        evidence = observe(result, output, errors, seen, seen_requests, n)
        for ns in result[:2]:
            for hdu in ns.get("m17_hdus", []):
                hdu._file.close()
        plt.close("all")
    route = None
    if scope is not None:
        route = {
            k: getattr(scope, k)
            for k in (
                "hits",
                "misses",
                "stores",
                "fallbacks",
                "peak_bytes",
                "retained_bytes",
                "evictions",
                "restored",
            )
        }
        expected = 4 * n * (len(result[-1]) - 1)
        require(scope.stores == scope.misses == 4 * n, route)
        require(scope.hits == expected and scope.restored and not scope.retained_bytes, route)
        require(
            calls
            == {
                (f"wcs.all_{op}", "rust", "repeated grid"): expected // 2
                for op in ("pix2world", "world2pix")
            },
            calls,
        )
    else:
        require(not calls, "reference used an accelerator")
    return dict(
        tier=tier,
        arm=arm,
        evidence=evidence,
        route=route,
        elapsed_ns=elapsed,
        stages_ns=result[-1],
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        native_sha256=digest(Path(_native.__file__).read_bytes()),
        versions={
            k: r.__version__ if k == "rastropy" else version(k)
            for k in (
                "astropy",
                "numpy",
                "reproject",
                "matplotlib",
                "pyvo",
                "scipy",
                "shapely",
                "rastropy",
            )
        },
        python=sys.version.split()[0],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("--download", action="store_true")
    p.add_argument("--tier", choices=TIERS)
    p.add_argument("--arm", choices=ARMS)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    prepare(args.inputs, args.download)
    if args.tier is None and args.download:
        return
    if not args.arm or not args.tier or not args.output:
        p.error("expected --tier, --arm and --output")
    result = measure(args.inputs, args.tier, args.arm)
    with args.output.open("x") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
