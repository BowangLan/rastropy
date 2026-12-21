"""Run an ordinary Python file with explicitly selected Astropy accelerators."""

import argparse
import builtins
import io
import json
import os
import sys
import textwrap
from contextlib import ExitStack, nullcontext
from importlib.machinery import SourceFileLoader
from types import ModuleType

import rastropy

# Limit the command to public scope factories. Never resolve a user-provided
# module path or Python expression. Each entry names a factory and its options.
SCOPES = {
    name.removeprefix("accelerate_").replace("_", "-"): (name, {})
    for name in rastropy.__all__
    if name.startswith(("accelerate_", "reuse_"))
}
SCOPES.update(
    {
        "ccd-arithmetic": ("accelerate_uncertainties", {"ccd_arithmetic": True}),
        "fits-getdata-unsigned": ("accelerate_fits_getdata", {"unsigned": True}),
        "fits-tables-masks": ("accelerate_fits_tables", {"masks": True}),
        "quantities-scalars": ("accelerate_quantities", {"scalars": True}),
        "tables-aggregate": ("accelerate_tables", {"aggregate": True}),
        "gammapy-sensitivity-grid": ("accelerate_gammapy_sensitivity", {"batch": True}),
        "gammapy-shared-model": ("accelerate_gammapy_covariance", {"shared_model": True}),
        "gammapy-joint": ("accelerate_gammapy_fits", {"joint": True}),
        "gammapy-batch": ("accelerate_gammapy_fits", {"batch": True}),
        "photutils-gaussians": ("accelerate_gaussians", {"photutils": True}),
        "photutils-centroids": ("accelerate_cutouts", {"photutils": True}),
        "reproject": ("reuse_pixel_mappings", {"reproject": True}),
        "reproject-bounded": (
            "accelerate_pixel_mappings",
            {"reproject": True, "max_bytes": 256 * 2**20, "bounded_roundtrip": True},
        ),
        "reproject-mappings": (
            "accelerate_pixel_mappings",
            {"reproject": True, "max_bytes": 256 * 2**20},
        ),
    }
)
# Offer an option only when its public factory ships in the installed build.
SCOPES = {k: spec for k, spec in SCOPES.items() if spec[0] in rastropy.__all__}


def _arguments(argv):
    parser = argparse.ArgumentParser(
        prog="python -m rastropy",
        usage="%(prog)s --scope NAME [--scope NAME ...] [--explain] [--audit | --audit-file FILE] "
        "script [args ...]",
        description=__doc__,
        allow_abbrev=False,
        epilog=(
            "Other commands\n"
            "  rastropy doctor [--probe]       Check the runtime and optionally test five calls\n"
            "  rastropy demo [--out DIR]      Compare two Astropy methods on real ZTF data\n"
            "  rastropy profile analysis.py    Run once and find expensive Astropy calls\n"
            "  rastropy profile --help         Compare repeatable scripts and verify results\n"
            "\nScopes available\n" + textwrap.fill(", ".join(sorted(SCOPES)))
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--scope",
        action="append",
        required=True,
        metavar="NAME",
        help="enter this scope before running the file (repeat for multiple scopes)",
    )
    audit = parser.add_mutually_exclusive_group()
    audit.add_argument(
        "--audit", action="store_true", help="write recorded dispatch counts as JSON to stderr"
    )
    audit.add_argument(
        "--audit-file", metavar="FILE", help="write the audit to a new file, preserving stderr"
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="audit with time-series fallback reasons and inactive scopes (stderr by default)",
    )
    # Two positional arguments would consume a literal -- after the filename.
    parser.add_argument("script", nargs=argparse.REMAINDER, help="Python file and its arguments")
    opts = parser.parse_args(argv)
    _validate_script(parser, opts)
    return opts


def _validate_script(parser, opts):
    seen = set()
    for name in opts.scope:
        if name not in SCOPES:
            parser.error(f"unknown scope {name!r}. Use --help to list scopes")
        factory, _ = SCOPES[name]
        if factory in seen:
            parser.error(f"repeated scope for {factory}")
        seen.add(factory)
    if opts.script[:1] == ["--"]:
        opts.script.pop(0)
    if not opts.script:
        parser.error("missing Python file")
    if not os.path.isfile(opts.script[0]):
        parser.error(f"expected a regular file at {opts.script[0]!r}")


def _script(argv):
    # This process belongs to the script until interpreter shutdown. In
    # particular, atexit handlers can still import __main__ and see its argv.
    path = argv[0] if os.path.isabs(argv[0]) else os.path.join(os.getcwd(), argv[0])
    with io.open_code(path) as source:
        code = compile(source.read(), path, "exec", dont_inherit=True)
    module = ModuleType("__main__")
    module.__annotations__ = {}
    module.__builtins__ = builtins
    module.__file__ = path
    module.__cached__ = None
    module.__loader__ = SourceFileLoader("__main__", path)
    sys.modules["__main__"] = module
    sys.argv = argv
    exec(code, vars(module))


def main():
    if sys.argv[1:2] == ["demo"]:
        from . import _demo

        return _demo.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] in ("profile", "doctor"):
        from . import _profile

        return _profile.main(sys.argv[1], sys.argv[2:])
    opts = _arguments(sys.argv[1:])
    # Reserve the file before the script can have side effects or change directories.
    stream = (
        open(opts.audit_file, "x", encoding="utf-8")
        if opts.audit_file is not None
        else nullcontext(sys.stderr)
    )
    with stream as audit:
        _run(opts, audit)


def _enter_scopes(stack, scopes):
    for name in scopes:
        factory, options = SCOPES[name]
        stack.enter_context(getattr(rastropy, factory)(**options))


def _calls(counts):
    return [
        dict(operation=op, backend=backend, reason=reason, calls=count)
        for (op, backend, reason), count in sorted(counts.items())
    ]


def _script_path(script):
    # Match Python's script search path before scopes inspect available packages.
    # The covariance guard must see any local ray module and a stable import path.
    if not sys.flags.safe_path:
        sys.path[0] = os.path.dirname(os.path.realpath(script))


def _run(opts, audit):
    _script_path(opts.script[0])
    counts = None
    try:
        with ExitStack() as stack:
            if opts.explain:
                counts = stack.enter_context(rastropy.capture_dispatch(details=True))
            _enter_scopes(stack, opts.scope)
            if not opts.explain and (opts.audit or opts.audit_file is not None):
                counts = stack.enter_context(rastropy.capture_dispatch())
            _script(opts.script)
    finally:
        if counts is not None:
            print(json.dumps({"rastropy_dispatch": _calls(counts)}), file=audit)


if __name__ == "__main__":
    main()
