"""Paired single-CPU FITS header and SDSS map benchmarks."""

import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from examples.sdss_redshift_maps import write_maps

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "repeat", "copies", "both")
CLOCKS = ("strip", "primary", "maps")
BATCH = 8
# name, bytes, SHA-256, rows, columns, cards, cards remaining
INPUTS = {
    "medium": (
        "Superset_DR12Q",
        115951680,
        "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84",
        546856,
        23,
        104,
        27,
    ),
    "large": (
        "DR16Q_v4",
        1718484480,
        "8dfc18a580dc137ca9a729ea7febc491aff61eea4953b91fc480ef7e85b70f6e",
        750414,
        183,
        375,
        1,
    ),
    "super": (
        "DR16Q_Superset_v3",
        2482200000,
        "f36ae9e4e6e6697a43ab20b744c04abf5111496efee8da6a5b44d430c00777d0",
        1440615,
        97,
        203,
        1,
    ),
}
SOURCES = (
    "run.py",
    "measure.sh",
    "METHOD.md",
    "../development275/schedule.py",
    "../../../examples/sdss_redshift_maps.py",
    "../../../uv.lock",
    "../../../rust/src/fits_header_copy.rs",
    "../../../src/rastropy/_fits_header_edits.py",
    "../../../src/rastropy/_fits_header_copy.py",
)


def input_file(out, tier):
    name, size, expected, *_ = INPUTS[tier]
    path = out / (name + ".fits")
    require(path.stat().st_size == size, "input size")
    with path.open("rb") as handle:
        require(hashlib.file_digest(handle, "sha256").hexdigest() == expected, "input checksum")
    return path


def independent(path, tier):
    with fits.open(path, memmap=True) as hdus:
        hdu = hdus[1]
        require(
            [len(hdu.data), len(hdu.columns), len(hdu.header), len(hdu.header.copy(strip=True))]
            == list(INPUTS[tier][3:]),
            "catalog dimensions",
        )
        ra, dec, z = (hdu.data[name].astype(float) for name in ("RA", "DEC", "Z_PIPE"))
        # histogramdd includes the last endpoint. Exclude z=5 and RA=360 explicitly.
        valid = (z < 5) & (ra < 360)
        image = np.histogramdd(
            (z[valid], dec[valid], ra[valid]),
            bins=(np.arange(21) / 4, np.arange(-90.0, 91.0), np.arange(361.0)),
        )[0][:, :, ::-1].astype(">i4")
        return dict(accepted=int(image.sum()), pixels=hashlib.sha256(image.tobytes()).hexdigest())


def products(folder):
    files = sorted(folder.glob("*"))
    require([f.name for f in files] == [f"z{i:02}.fits" for i in range(20)], "map names")
    content = hashlib.sha256()
    pixels = hashlib.sha256()
    accepted = 0
    for i, path in enumerate(files):
        content.update(path.read_bytes())
        with fits.open(path) as hdus:
            hdus.verify("exception")
            h = hdus[0].header
            a = hdus[0].data
            require(len(hdus) == 1 and a.shape == (180, 360) and a.dtype == ">i4", "map shape")
            require(
                h["ZMIN"] == i / 4 and h["ZMAX"] == (i + 1) / 4 and h["BUNIT"] == "count", "bin"
            )
            pixels.update(a.tobytes())
            accepted += int(a.sum())
    return dict(accepted=accepted, pixels=pixels.hexdigest(), files=content.hexdigest())


def digest(h):
    return hashlib.sha256(h.tostring().encode("ascii")).hexdigest()


def measure(call):
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    value = call()
    elapsed = time.perf_counter_ns() - start
    return value, [elapsed, time.process_time_ns() - cpu]


def worker(out, tier, arm):
    path = out / (INPUTS[tier][0] + ".fits")
    rt = None
    if arm in ARMS[2:]:
        import rastropy as rt
        from rastropy import _native

        module = Path(_native.__file__).resolve()
        require(
            module.parent == out / "site/rastropy"
            and Path(rt.__file__).resolve().parent == module.parent,
            "installed wheel",
        )
    else:
        require("rastropy" not in sys.modules, "stock isolation")

    def scopes():
        stack = ExitStack()
        if rt:
            stack.enter_context(rt.accelerate_fits_header_copies())
            if arm == "both":
                stack.enter_context(rt.accelerate_fits_header_edits())
        return stack

    template = fits.getheader(path, 1)
    plane = np.zeros((180, 360), dtype=np.int32)
    source = digest(template)
    methods = fits.Header.strip, fits.Header.copy, fits.Header.__delitem__
    for line in sys.stdin:
        warm = line.strip() == "warm"
        clocks = {}
        with (
            tempfile.TemporaryDirectory(dir=out) as tmp,
            warnings.catch_warnings(),
            rt.capture_dispatch() if warm and rt else nullcontext({}) as dispatch,
        ):
            warnings.simplefilter("error")
            headers = [template.copy() for _ in range(BATCH)]
            with scopes():
                result, clocks["strip"] = measure(lambda: [h.strip() for h in headers])
                hdus, clocks["primary"] = measure(
                    lambda: [fits.PrimaryHDU(plane, header=template) for _ in headers]
                )

            def maps():
                with scopes():
                    write_maps(path, Path(tmp) / "maps")

            _, clocks["maps"] = measure(maps)
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            require(
                methods == (fits.Header.strip, fits.Header.copy, fits.Header.__delitem__), "restore"
            )
            require(result == [None] * BATCH and digest(template) == source, "return and template")
            require(all(h.data is plane for h in hdus) and not plane.any(), "array alias")
            stripped = {digest(h) for h in headers}
            products_h = {digest(h.header) for h in hdus}
            require(len(stripped) == len(products_h) == 1, "batch agreement")
            checks = dict(
                source=source,
                strip=stripped.pop(),
                primary=products_h.pop(),
                **products(Path(tmp) / "maps"),
            )
            output = dict(
                arm=arm,
                clocks=clocks,
                peak_kib=peak,
                checks=checks,
                dispatch={"/".join(k): v for k, v in dispatch.items()},
            )
        print(json.dumps(output), flush=True)


def main(out, tier):
    path = input_file(out, tier)
    reference = independent(path, tier)
    binary = next((out / "site/rastropy").glob("*.so"))
    metadata = dict(
        tier=tier,
        input=INPUTS[tier],
        oracle=reference,
        host=host(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        binary=sha(binary),
        wheel=sha(next((out / "wheels").glob("*.whl"))),
        sources={f: sha(HERE / f) for f in SOURCES},
        batch=BATCH,
    )
    rounds = []
    with ExitStack() as stack:
        workers = {}
        for arm in ARMS:
            env = os.environ.copy()
            if arm in ARMS[2:]:
                env["PYTHONPATH"] = str(out / "site") + os.pathsep + str(ROOT)
            proc = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, "-Bs", __file__, out, tier, arm],
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                )
            )
            workers[arm] = proc
        for index, order in enumerate([ARMS, *orders(ARMS, 5)]):
            visits = []
            for arm in order:
                proc = workers[arm]
                print("warm" if index == 0 else "score", file=proc.stdin, flush=True)
                row = json.loads(proc.stdout.readline())
                require(
                    row["arm"] == arm and reference.items() <= row["checks"].items(),
                    "independent pixel oracle",
                )
                if not rounds and not visits:
                    baseline = row["checks"]
                require(row["checks"] == baseline, "header and output bytes")
                visits.append(row)
            rounds.append(visits)
            print(tier, index, "verified", flush=True)
        for proc in workers.values():
            proc.stdin.close()
            require(proc.wait(timeout=30) == 0, "worker exited with error")
    input_file(out, tier)
    (out / "run.json").write_text(
        json.dumps(dict(**metadata, rounds=rounds), sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 3:
        main(out, sys.argv[2])
    else:
        worker(out, *sys.argv[2:])
