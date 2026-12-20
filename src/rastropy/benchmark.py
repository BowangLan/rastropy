"""Compare a deterministic Astropy script with and without Rastropy scopes.

Each run starts in an empty temporary directory. Pass absolute input paths
and relative output names. Use only trusted, repeatable scripts. The working
directory does not isolate network, absolute paths or other external effects.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Timer
from time import perf_counter_ns

import astropy
import numpy as np

import rastropy
from rastropy.__main__ import _validate_script
from rastropy._benchmark_report import (
    ARMS,
    files,
    fingerprint,
    schedule,
    summarize,
    verify,
)

_THREADS = ("OPENBLAS", "MKL", "OMP", "NUMEXPR", "RAYON")


def _arguments(argv):
    parser = argparse.ArgumentParser(
        prog="python -m rastropy.benchmark",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="new directory for timings and charts")
    target.add_argument(
        "--check", type=Path, help="verify a saved report without running the script"
    )
    parser.add_argument(
        "--scope", action="append", metavar="NAME", help="repeat as for python -m rastropy"
    )
    parser.add_argument(
        "--rounds", type=int, default=12, help="multiple of 6 from 6 to 120 (default 12)"
    )
    parser.add_argument("--timeout", type=int, default=600, help="seconds per run (default 600)")
    parser.add_argument(
        "--threads", type=int, default=1, help="numeric library threads (default 1)"
    )
    parser.add_argument("script", nargs=argparse.REMAINDER, help="Python file and its arguments")
    opts = parser.parse_args(argv)
    if opts.check is not None:
        if opts.scope or opts.script:
            parser.error("--check does not run scripts or accept scopes")
        return opts
    if not opts.scope:
        parser.error("give at least one --scope")
    _validate_script(parser, opts)
    _validate_measurement(parser, opts)
    return opts


def _validate_measurement(parser, opts):
    if opts.rounds not in range(6, 121, 6):
        parser.error("--rounds must be a multiple of 6 from 6 to 120")
    if min(opts.threads, opts.timeout) <= 0:
        parser.error("--threads and --timeout must be positive")
    if os.path.lexists(opts.out):
        parser.error("--out must name a new directory")
    opts.script[0] = os.path.abspath(opts.script[0])


def _digest(file):
    with file.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _inputs(argv):
    # Record only argument positions and content fingerprints, never full paths.
    return [
        dict(position=i, bytes=path.stat().st_size, sha256=_digest(path))
        for i, arg in enumerate(argv[1:], start=1)
        if (path := Path(arg)).is_absolute() and path.is_file()
    ]


def _system(threads):
    from rastropy import _native

    system = dict(
        os=platform.system(),
        machine=platform.machine(),
        threads=threads,
        native_sha256=_digest(Path(_native.__file__)),
    )
    if hasattr(os, "sched_getaffinity"):
        system["cpus"] = sorted(os.sched_getaffinity(0))
    if sys.platform == "linux":
        try:
            with Path("/proc/cpuinfo").open(errors="replace") as info:
                for line in info:
                    if line.startswith("model name"):
                        system["model"] = line.partition(":")[2].strip()
                        break
        except OSError:
            pass
    return system


def _observe(work):
    """Hash file contents in name order, including the names and empty directories."""
    entries = []
    size = 0
    count = 0
    if not stat.S_ISDIR(work.lstat().st_mode):
        raise ValueError("script replaced its working directory")
    pending = list(work.iterdir())
    while pending:
        path = pending.pop()
        info = path.lstat()
        name = path.relative_to(work).as_posix()
        if stat.S_ISREG(info.st_mode):
            entries.append((name, info.st_size, _digest(path)))
            count += 1
            size += info.st_size
        elif stat.S_ISDIR(info.st_mode):
            entries.append((name,))
            pending.extend(path.iterdir())
        else:
            raise ValueError("script output must contain only regular files and directories")
    observed = dict(files=count, bytes=size, tree=fingerprint(sorted(entries)))
    for key in ("stdout", "stderr"):
        path = work.parent / key
        observed[key] = _digest(path)
        observed[key + "_bytes"] = path.stat().st_size
    if not size and not observed["stdout_bytes"]:
        raise ValueError("no observable result: write a nonempty file or print a result to stdout")
    return observed


def _visit(opts, folder, arm, audit, env):
    command = [sys.executable]
    path = folder / ("profile.json" if arm == "profile" else "dispatch.json")
    if arm == "profile":
        command += ["-m", "rastropy", "profile", "--json", str(path), "--"]
    elif arm == "rastropy":
        command += ["-m", "rastropy"]
        for name in opts.scope:
            command += ["--scope", name]
        if audit:
            command += ["--explain", "--audit-file", str(path)]
    command.extend(opts.script)
    work = folder / "work"
    work.mkdir()
    with (folder / "stdout").open("wb") as stdout, (folder / "stderr").open("wb") as stderr:
        start = perf_counter_ns()
        # wait(timeout=...) can poll in 50 ms steps on POSIX. Use a blocking
        # wait for the clock and a separate watchdog for a stuck child.
        with subprocess.Popen(
            command, env=env, cwd=work, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr
        ) as result:
            timer = Timer(opts.timeout, result.kill)
            timer.start()
            try:
                result.wait()
                wall = perf_counter_ns() - start
            except BaseException:
                result.kill()
                raise
            finally:
                timer.cancel()
                timer.join()
        if wall > opts.timeout * 1_000_000_000:
            raise ValueError(f"{arm} exceeded {opts.timeout} seconds")
    if result.returncode:
        with (folder / "stderr").open("rb") as source:
            source.seek(max(0, (folder / "stderr").stat().st_size - 2048))
            detail = source.read().decode("utf-8", errors="replace")
        raise ValueError(f"{arm} failed with exit {result.returncode}\n{detail}")
    observed = _observe(work)
    shutil.rmtree(work)
    if arm == "profile":
        return json.loads(path.read_bytes()), observed
    calls = json.loads(path.read_bytes())["rastropy_dispatch"] if audit else []
    return dict(arm=arm, wall_ns=wall, output=fingerprint(observed), dispatch=calls), observed


def _measure(opts, *, discover=None):
    script = Path(opts.script[0])
    before = _digest(script)
    inputs = _inputs(opts.script)
    env = os.environ.copy()
    if env.get("PYTHONPATH"):
        env["PYTHONPATH"] = os.pathsep.join(
            os.path.abspath(p) for p in env["PYTHONPATH"].split(os.pathsep)
        )
    env.update(PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    env.update({key + "_NUM_THREADS": str(opts.threads) for key in _THREADS})
    env.setdefault("MPLBACKEND", "Agg")
    reference = None
    visits = []
    with tempfile.TemporaryDirectory(prefix="rastropy-bench-") as tmp:
        if discover:
            # An unscoped discovery run has its own directory and profiler.
            # Its outputs must agree too. It never enters the timed ratios.
            baseline, reference = _visit(opts, Path(tmp), "profile", False, env)
            opts.scope = discover(baseline, opts.scope)
            if before != _digest(script) or inputs != _inputs(opts.script):
                raise ValueError("script or absolute input changed during profiling")
        for i, order in enumerate((ARMS, *schedule(opts.rounds))):
            block = []
            for arm in order:
                row, result = _visit(opts, Path(tmp), arm, i == 0 and arm == "rastropy", env)
                if reference is None:
                    reference = result
                if result != reference:
                    changed = ", ".join(k for k in result if reference[k] != result[k])
                    if discover and i == 0 and arm == "stock":
                        raise ValueError(f"profiling changed the observed output ({changed})")
                    raise ValueError(f"{arm} differs from stock in round {i} ({changed})")
                block.append(row)
            visits.append(block)
            print(
                "Warmup verified" if i == 0 else f"Round {i}/{opts.rounds} verified",
                file=sys.stderr,
                flush=True,
            )
    if before != _digest(script):
        raise ValueError("script changed during the benchmark")
    if inputs != _inputs(opts.script):
        raise ValueError("an absolute file argument changed during the benchmark")
    report = dict(
        schema=1,
        script=script.name,
        script_sha256=before,
        arguments_sha256=fingerprint(opts.script[1:]),
        input_files=inputs,
        scopes=opts.scope,
        versions=dict(
            python=platform.python_version(),
            astropy=astropy.__version__,
            numpy=np.__version__,
            rastropy=rastropy.__version__,
        ),
        system=_system(opts.threads),
        rounds=opts.rounds,
        observed=reference,
        visits=visits,
    )
    if discover:
        report["profile"] = baseline
        report["profile_output"] = fingerprint(reference)
    return report


def main(argv=None):
    _execute(_arguments(argv))


def _execute(opts, *, discover=None):
    try:
        if not discover and opts.check is not None:
            verify(opts.check)
            print("Verified the paired measurements and charts.")
            return
        report = _measure(opts, discover=discover)
        pages = files(report)
        opts.out.mkdir(parents=True)
        for name, content in pages.items():
            with (opts.out / name).open("xb") as file:
                file.write(content)
        summary = summarize(report)
        if discover:
            times = summary["median_ns"]
            print(
                f"Launch to exit · Astropy {times['stock'] / 1e9:.3f} s · "
                f"Rastropy {times['rastropy'] / 1e9:.3f} s · "
                f"Astropy repeat {times['repeat'] / 1e9:.3f} s"
            )
            print(f"All checked outputs matched · {summary['rust_calls']:,} Rust calls in warmup")
        print(summary["verdict"])
        print(f"Open {opts.out / 'compare.html'}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"Benchmark failed. {exc}") from None


if __name__ == "__main__":
    main()
