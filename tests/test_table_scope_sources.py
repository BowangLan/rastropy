"""Re-entry can reuse immutable parsing work without reusing a guard verdict."""

from pathlib import Path

import numpy as np
import pytest
from astropy.table import Table
from astropy.table.groups import TableGroups

from rastropy import _table_scope, accelerate_tables
from rastropy.table import grouped


def test_scope_reads_changed_bytes_even_with_equal_path_length_and_mtime(tmp_path, monkeypatch):
    import os

    module_path = tmp_path / "grouped.py"
    original = Path(grouped.__file__).read_bytes()
    changed = original.replace(b"return None", b"return True", 1)
    assert changed != original and len(changed) == len(original)
    module_path.write_bytes(original)
    stamp = module_path.stat()
    monkeypatch.setattr(grouped, "__file__", str(module_path))
    descriptors = Table.group_by, TableGroups.aggregate
    with accelerate_tables(aggregate=True):
        pass
    module_path.write_bytes(changed)
    os.utime(module_path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    with pytest.raises(RuntimeError, match="noncanonical original/helper code"):
        with accelerate_tables(aggregate=True):
            pytest.fail("old file admission reused")
    assert descriptors == (Table.group_by, TableGroups.aggregate)
    module_path.write_bytes(original)
    with accelerate_tables(aggregate=True):
        pass


def test_cached_sources_still_check_live_defaults_and_numpy(monkeypatch):
    original = Table.group_by, TableGroups.aggregate
    with accelerate_tables(aggregate=True):
        pass
    with monkeypatch.context() as patch:
        patch.setattr(grouped._plain_metadata, "__defaults__", (1,))
        with pytest.raises(RuntimeError, match="noncanonical original/helper defaults"):
            with accelerate_tables(aggregate=True):
                pytest.fail("stale defaults admitted")
    with monkeypatch.context() as patch:
        patch.setattr(np.ma, "mean", np.mean)
        with pytest.raises(RuntimeError, match="function guard drift"):
            with accelerate_tables(aggregate=True):
                pytest.fail("stale reducer admitted")
    assert original == (Table.group_by, TableGroups.aggregate)


def test_parse_cache_bounded_read_only_and_reused():
    parse = _table_scope._source_descriptors
    parse.cache_clear()
    with accelerate_tables(aggregate=True):
        pass
    cold = parse.cache_info()
    with accelerate_tables(aggregate=True):
        pass
    warm = parse.cache_info()
    assert warm.hits - cold.hits == cold.misses > 0
    assert cold.misses == warm.misses
    for i in range(20):
        codes, defaults = parse("module.py", f"def test(n={i}): return n".encode())
        with pytest.raises(TypeError):
            codes["test", 1] = None
        with pytest.raises(TypeError):
            defaults["test", 1] = None
    assert parse.cache_info().currsize == parse.cache_info().maxsize == 12
    parse.cache_clear()
