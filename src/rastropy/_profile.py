"""Profile one trusted Python script and suggest scopes from observed Astropy calls."""

import argparse
import cProfile
import hashlib
import json
import os
import platform
import sys
from contextlib import ExitStack, nullcontext
from pathlib import Path
from time import perf_counter_ns

import astropy
import numpy as np

import rastropy

from .__main__ import SCOPES, _calls, _enter_scopes, _script, _script_path, _validate_script
from ._timeseries_checks import (
    ARM64,
    PREVIEW8,
    blocks_fp_issue,
    blocks_source_issue,
    bls_issue,
    runtime_issue,
)

# (relative Python source, qualified code name). Never infer a route from an
# import, a script filename, a method name alone, or a string in user input.
_SCOPES = {
    ("stats/bayesian_blocks.py", "bayesian_blocks"): "bayesian-blocks",
    ("stats/bayesian_blocks.py", "FitnessFunc.fit"): "bayesian-blocks",
    ("stats/funcs.py", "bootstrap"): "bootstrap",
    ("stats/jackknife.py", "jackknife_stats"): "jackknife",
    ("stats/biweight.py", "biweight_scale"): "biweight",
    ("stats/biweight.py", "biweight_midvariance"): "biweight",
    ("stats/biweight.py", "biweight_location"): "biweight",
    ("stats/sigma_clipping.py", "sigma_clip"): "sigma-clip",
    ("stats/sigma_clipping.py", "sigma_clipped_stats"): "sigma-clip",
    ("stats/sigma_clipping.py", "SigmaClip.__call__"): "sigma-clip",
    ("timeseries/periodograms/bls/core.py", "BoxLeastSquares.power"): "transit-search",
    ("timeseries/periodograms/bls/core.py", "BoxLeastSquares.autopower"): "transit-search",
    ("timeseries/periodograms/lombscargle/core.py", "LombScargle.power"): "lomb-scargle",
    ("timeseries/periodograms/lombscargle/core.py", "LombScargle.autopower"): "lomb-scargle",
    ("timeseries/downsample.py", "aggregate_downsample"): "binning-pipeline",
    ("table/table.py", "Table.group_by"): "tables",
    ("table/operations.py", "unique"): "tables",
    ("table/operations.py", "hstack"): "hstack",
    ("table/operations.py", "vstack"): "vstack",
    ("table/table.py", "Table.sort"): "table-sort",
    ("table/table.py", "Table.argsort"): "table-sort",
    ("units/quantity.py", "Quantity.__new__"): "quantities",
    ("io/fits/hdu/hdulist.py", "fitsopen"): "fits-open",
    ("io/fits/convenience.py", "getval"): "fits-getval",
    ("io/fits/convenience.py", "getheader"): "fits-getheader",
    ("io/fits/convenience.py", "getdata"): "fits-getdata",
    ("io/fits/convenience.py", "info"): "fits-info",
    ("io/fits/header.py", "Header.strip"): "fits-header-edits",
    ("io/fits/header.py", "Header.copy"): "fits-header-copies",
    ("wcs/wcs.py", "WCS.__init__"): "wcs-headers",
    ("wcs/wcs.py", "WCS.deepcopy"): "wcs-copies",
    ("wcs/utils.py", "proj_plane_pixel_scales"): "wcs-axes",
    ("nddata/utils.py", "Cutout2D.__init__"): "cutouts",
    ("nddata/blocks.py", "block_reduce"): "blocks",
    ("nddata/blocks.py", "block_replicate"): "blocks",
    ("coordinates/sky_coordinate.py", "SkyCoord.__init__"): "coordinates",
    ("coordinates/sky_coordinate.py", "SkyCoord.apply_space_motion"): "space-motion",
    ("coordinates/earth.py", "EarthLocation.from_geodetic"): "geodetic",
    ("coordinates/earth.py", "EarthLocation.to_geodetic"): "geodetic",
    ("time/core.py", "Time.to_datetime"): "datetime",
}
_SCOPES = {k: scope for k, scope in _SCOPES.items() if scope in SCOPES}


def _native_digest(native):
    """Identify the installed extension without reporting paths or installer metadata."""
    try:
        with Path(native.__file__).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def _environment():
    versions = dict(
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        rastropy=rastropy.__version__,
    )
    common = runtime_issue()
    bls = blocks = common
    digest = None
    try:
        from . import _native
    except (ImportError, OSError):
        bls = blocks = "native extension unavailable"
    else:
        digest = _native_digest(_native)
        if not common:
            if not hasattr(_native, "bls_likelihood"):
                bls = "BLS kernel unavailable"
            elif ARM64 or PREVIEW8:
                from astropy.timeseries.periodograms.bls import _impl

                bls = bls_issue(_native, _impl)
            if not all(
                hasattr(_native, name)
                for name in (
                    "bayesian_events",
                    "bayesian_measures",
                    "bayesian_visits",
                    "short_stack_fp_supported",
                )
            ):
                blocks = "Bayesian Blocks kernel unavailable"
            elif (reason := blocks_fp_issue(_native)) is not None:
                blocks = reason
                if sys.platform == "linux" and platform.machine() == "x86_64":
                    bls = blocks
            elif PREVIEW8 and (reason := blocks_source_issue()):
                blocks = reason
            elif np.geterr() != {
                "divide": "warn",
                "over": "warn",
                "under": "ignore",
                "invalid": "warn",
            }:
                blocks = "requires the default NumPy floating-point error settings"
    return dict(
        versions=versions,
        edition="timeseries" if PREVIEW8 else "full",
        timeseries_reference=rastropy._TIMESERIES_REFERENCE,
        native_sha256=digest,
        platform=f"{platform.system()} {platform.machine()}",
        issues={"bayesian-blocks": blocks, "transit-search": bls},
    )


def _runtime_lines(env):
    yield " · ".join([env["platform"], *(f"{name} {v}" for name, v in env["versions"].items())])
    yield f"  {env['edition']} build · time-series reference Astropy {env['timeseries_reference']}"
    yield f"  Native SHA-256  {env['native_sha256'] or 'unavailable'}"
    for name, issue in env["issues"].items():
        yield f"  {name}  {issue or 'basic runtime checks passed'}"
    yield "Input, binding and numerical checks still apply at each call."


def _reachable(entries, script):
    """Follow calls from the script without traversing module initialization.

    cProfile aggregates calls by code, so a reachable helper can still include
    time spent in other contexts. Never treat these edges as a dynamic trace.
    """
    by_id = {id(entry.code): entry for entry in entries}
    roots = [
        entry
        for entry in entries
        if not isinstance(entry.code, str)
        and entry.code.co_name == "<module>"
        and entry.code.co_filename == script
    ]
    seen = set()
    while roots:
        entry = roots.pop()
        if id(entry.code) in seen:
            continue
        seen.add(id(entry.code))
        yield entry
        for call in entry.calls or ():
            code = call.code
            if isinstance(code, str):
                continue
            if code.co_name == "<module>" or code.co_filename.startswith("<frozen importlib"):
                continue
            if id(code) in by_id:
                roots.append(by_id[id(code)])


def _operations(entries, script):
    root = os.path.dirname(os.path.abspath(astropy.__file__)) + os.sep
    rows = []
    for entry in _reachable(entries, script):
        code = entry.code
        source = code.co_filename
        if not source.startswith(root) or not source.endswith(".py"):
            continue
        if code.co_name.startswith("<") or "<locals>" in code.co_qualname:
            continue
        rel = source[len(root) :].replace(os.sep, "/")
        scope = _SCOPES.get((rel, code.co_qualname))
        # Decorator implementations and import machinery obscure the work.
        if not scope and (rel.startswith("utils/decorators") or code.co_name == "__getattr__"):
            continue
        name = rel[:-3].replace("/", ".") + "." + code.co_qualname
        if scope:
            public = "fits" if rel.startswith("io/fits/") else rel.partition("/")[0]
            name = public + "." + ("open" if code.co_name == "fitsopen" else code.co_qualname)
        rows.append(
            dict(
                operation=name,
                calls=entry.callcount,
                inclusive_ns=round(entry.totaltime * 1e9),
                self_ns=round(entry.inlinetime * 1e9),
                scope=scope,
            )
        )
    rows.sort(key=lambda row: (-row["inclusive_ns"], row["operation"]))
    # Include the most expensive call for each suggested scope even when it
    # ranks below the main table. Never sum inclusive parent and child times.
    first = {}
    for index, row in enumerate(rows):
        if row["scope"] is not None:
            first.setdefault(row["scope"], index)
    return [row for i, row in enumerate(rows) if i < 10 or i in first.values()]


def _suggestions(info):
    return list(dict.fromkeys(row["scope"] for row in info["operations"] if row["scope"]))


def _lines(info):
    yield f"Rastropy profile · one run · {info['elapsed_ns'] / 1e9:.3f} s · {info['outcome']}"
    yield "Includes profiler overhead. Nested calls overlap."
    if info["operations"]:
        yield "   Total ms    Self ms     Calls  Astropy operation"
        for row in info["operations"]:
            total, own = row["inclusive_ns"] / 1e6, row["self_ns"] / 1e6
            yield f"{total:11.3f} {own:10.3f} {row['calls']:9,d}  {row['operation']}"
    else:
        yield "No Astropy Python functions identified outside imports."
    suggested = _suggestions(info)
    if suggested:
        yield "Candidate scopes, ordered by the most expensive matching call"
        for name in suggested:
            label = next(row["operation"] for row in info["operations"] if row["scope"] == name)
            yield f"  --scope {name}   {label}"
    if info["dispatch"]:
        yield "Recorded decisions"
        for row in info["dispatch"]:
            reason = "  " + row["reason"] if row["reason"] else ""
            yield f"  {row['calls']:,} × {row['operation']}  {row['backend']}{reason}"
    elif info["scopes"]:
        yield "No decisions recorded. Calls may have bypassed the selected hooks."
    elif suggested:
        yield f"Check one route with rastropy profile --scope {suggested[0]} SCRIPT"
    yield from _runtime_lines(info["runtime"])


def _once(opts):
    monitoring = getattr(sys, "monitoring", None)
    if sys.getprofile() is not None or (
        monitoring is not None and monitoring.get_tool(monitoring.PROFILER_ID) is not None
    ):
        raise SystemExit("An active profiler would be replaced. Disable it before profiling.")
    runtime = _environment()
    destination = (
        opts.json.open("x", encoding="utf-8") if opts.json is not None else nullcontext(sys.stderr)
    )
    with destination as stream, rastropy.capture_dispatch(details=True) as calls:
        _script_path(opts.script[0])
        filename = opts.script[0]
        if not os.path.isabs(filename):
            filename = os.path.join(os.getcwd(), filename)
        prof = cProfile.Profile()
        outcome = "failed"
        started = perf_counter_ns()
        try:
            with ExitStack() as stack:
                _enter_scopes(stack, opts.scope)
                prof.enable()
                try:
                    _script(opts.script)
                finally:
                    prof.disable()
            outcome = "completed"
        except SystemExit as exc:
            success = exc.code is None or (type(exc.code) in (bool, int) and exc.code == 0)
            outcome = "completed" if success else "exited early"
            raise
        finally:
            info = dict(
                schema=1,
                elapsed_ns=perf_counter_ns() - started,
                outcome=outcome,
                runtime=runtime,
                scopes=opts.scope,
                operations=_operations(prof.getstats(), filename),
                dispatch=_calls(calls),
            )
            if opts.json is None:
                print("\n".join(_lines(info)), file=stream)
            else:
                print(json.dumps(info, indent=2, allow_nan=False), file=stream)


def _choose(info, scopes):
    print("\n".join(_lines(info)), file=sys.stderr)
    if info["outcome"] != "completed":
        raise ValueError("the initial profiling run did not complete")
    if info["dispatch"]:
        raise ValueError("the profile already used Rastropy. Compare a script with stock imports")
    if scopes:
        return scopes
    candidates = _suggestions(info)
    if not candidates:
        raise ValueError("no matching Astropy operation observed. Specify --scope to compare")
    name = candidates[0]
    print(f"Comparing --scope {name} from the most expensive mapped call.", file=sys.stderr)
    return [name]


def _arguments(argv):
    parser = argparse.ArgumentParser(
        prog="rastropy profile",
        description="Run a script once. Report timings and candidate scopes on stderr.",
        allow_abbrev=False,
        epilog=(
            "Use --compare only with trusted, deterministic scripts. It executes the script "
            "22 times by default in fresh directories. Use absolute inputs and relative outputs. "
            "Network access, absolute paths and other side effects are not isolated."
        ),
    )
    parser.add_argument(
        "--scope",
        action="append",
        default=[],
        metavar="NAME",
        help="enable this scope for one run or choose it for the comparison (repeatable)",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", type=Path, metavar="FILE", help="write profile to a new file")
    output.add_argument(
        "--compare",
        dest="out",
        type=Path,
        metavar="DIR",
        help="REPEAT a script in fresh processes and compare one suggested scope or your choices",
    )
    parser.add_argument("--rounds", type=int, help="comparison rounds, 6 to 120 by 6 (default 6)")
    parser.add_argument("--threads", type=int, help="numerical threads in comparisons (default 1)")
    parser.add_argument("--timeout", type=int, help="comparison seconds per process (default 600)")
    parser.add_argument("script", nargs=argparse.REMAINDER, help="Python file and its arguments")
    opts = parser.parse_args(argv)
    _validate_script(parser, opts)
    if opts.out is not None:
        from .benchmark import _validate_measurement

        opts.rounds = 6 if opts.rounds is None else opts.rounds
        opts.threads = 1 if opts.threads is None else opts.threads
        opts.timeout = 600 if opts.timeout is None else opts.timeout
        _validate_measurement(parser, opts)
    elif any(v is not None for v in (opts.rounds, opts.threads, opts.timeout)):
        parser.error("--rounds, --timeout and --threads require --compare")
    elif opts.json is not None and os.path.lexists(opts.json):
        parser.error("--json must name a new file")
    return opts


def main(command, argv):
    if command == "doctor":
        parser = argparse.ArgumentParser(
            prog="rastropy doctor", description="Check the time-series runtime.", allow_abbrev=False
        )
        parser.add_argument("--json", action="store_true", help="print machine-readable results")
        parser.add_argument(
            "--probe",
            action="store_true",
            help="check native and fallback answers against Astropy on five synthetic inputs",
        )
        opts = parser.parse_args(argv)
        env = _environment()
        lines = list(_runtime_lines(env))
        code = 0
        if opts.probe:
            from . import _probe

            env["probes"], code = _probe.run()
            lines.extend(_probe.lines(env["probes"]))
        print(json.dumps(env) if opts.json else "\n".join(lines))
        if code:
            raise SystemExit(code)
        return
    opts = _arguments(argv)
    if opts.out is None:
        _once(opts)
        return

    from .benchmark import _execute

    runs = (opts.rounds + 1) * 3 + 1
    print(f"Comparison requested. Up to {runs} script executions.", file=sys.stderr, flush=True)
    _execute(opts, discover=_choose)
