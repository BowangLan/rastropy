"""Alias unaccelerated imports to their actual Astropy modules.

Do not copy Astropy source or create duplicate class registries, unit systems,
configuration namespaces or I/O registries. Local accelerators take precedence.
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from pathlib import Path

_LOCAL_ROOT = Path(__file__).parent.resolve()


def cache_loaded_aliases(reference_module):
    """Share loaded descendants without importlib changing parent attributes.

    Astropy often exports a function with the same name as its source module,
    e.g. ``visualization.hist``. Importing a new alias would assign that source
    module onto the shared parent and overwrite the reference function. Caching
    the alias first preserves Python's normal already-imported-module behavior.
    Real rastropy source modules always retain precedence.
    """
    prefix = reference_module.__name__ + "."
    for name, module in list(sys.modules.items()):
        if module is None or not (name == reference_module.__name__ or name.startswith(prefix)):
            continue
        if not name.startswith("astropy."):
            continue
        if getattr(getattr(module, "__spec__", None), "_initializing", False):
            # Do not bypass another reference module's active import lock.
            continue
        relative = name[len("astropy.") :]
        local = _LOCAL_ROOT.joinpath(*relative.split("."))
        if local.with_suffix(".py").is_file() or (local / "__init__.py").is_file():
            continue
        sys.modules.setdefault("rastropy." + relative, module)


class _AstropyAliasLoader(importlib.abc.Loader):
    def __init__(self, target):
        self.target = target

    def create_module(self, spec):
        module = importlib.import_module(self.target)
        cache_loaded_aliases(module)
        self.original_spec = module.__spec__
        return module

    def exec_module(self, module):
        # importlib assigns the alias spec even for an existing module. Preserve
        # the reference module's metadata for reload, resources and pickling.
        module.__spec__ = self.original_spec


class _AstropyAliasFinder(importlib.abc.MetaPathFinder):
    # A reload creates a new class object. Use a stable marker so repeated
    # install/reload does not accumulate persistent import hooks.
    _rastropy_alias_finder = True

    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith("rastropy."):
            return None
        # Real rastropy files always win, including our extension.
        local = importlib.machinery.PathFinder.find_spec(fullname, path)
        if (
            local is not None
            and local.origin is not None
            and Path(local.origin).resolve().is_relative_to(_LOCAL_ROOT)
        ):
            return None
        original = "astropy." + fullname[len("rastropy.") :]
        try:
            spec = importlib.util.find_spec(original)
        except (ModuleNotFoundError, ValueError):
            return None
        if spec is None:
            return None
        return importlib.util.spec_from_loader(
            fullname,
            _AstropyAliasLoader(original),
            is_package=spec.submodule_search_locations is not None,
        )


def install_aliases():
    if not any(getattr(finder, "_rastropy_alias_finder", False) for finder in sys.meta_path):
        sys.meta_path.insert(0, _AstropyAliasFinder())


def bind_local_exports(parent_name, leaf, export_names):
    """Preload a local source shim and refresh its current parent exports.

    Parent ``__getattr__`` forwarding must not return an Astropy source module
    before an ordinary ``from parent import leaf`` can find the local shim.
    Refresh cached shims after a parent reload without executing source twice.
    Only a module backed by its expected real local file may receive bindings.
    """
    parent = sys.modules[parent_name]
    exports = {name: vars(parent)[name] for name in export_names}
    fullname = parent_name + "." + leaf
    module = importlib.import_module(fullname)
    relative = fullname[len("rastropy.") :]
    expected = _LOCAL_ROOT.joinpath(*relative.split(".")).with_suffix(".py").resolve()
    origin = getattr(getattr(module, "__spec__", None), "origin", None)
    if (
        module.__name__ != fullname
        or module.__package__ != parent_name
        or origin is None
        or Path(origin).resolve() != expected
        or not expected.is_file()
    ):
        raise ImportError(f"refusing to bind exports into non-local module {fullname!r}")
    for name, value in exports.items():
        setattr(module, name, value)
    # histogram/convolve intentionally name both a module and a public callable.
    # Match Astropy's preload-then-reexport pattern, including cached imports.
    setattr(parent, leaf, exports.get(leaf, module))
    return module
