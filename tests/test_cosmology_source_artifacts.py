"""Source/default cache correctness, not numerical or performance qualification.

Root executes in a genuine candidate profile. No mutable cached model/data or
result is introduced. Existing209 native/public/lifecycle tests remain required.
"""

import ast
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
from rastropy_cosmology_test_runtime import SCOPE_RUNTIME_SUPPORTED, SCOPE_SUCCESS_SKIP_REASON

pytestmark = pytest.mark.skipif(not SCOPE_RUNTIME_SUPPORTED, reason=SCOPE_SUCCESS_SKIP_REASON)
if SCOPE_RUNTIME_SUPPORTED:
    from rastropy import _cosmology_scope as module
else:
    module = None


def fixture_module(
    tmp_path,
    monkeypatch,
    source="def probe(value=1, *, cfg={'a': [1, 2]}):\n    return value\n",
    stem="probe",
):
    path = tmp_path / (stem + ".py")
    path.write_text(source)
    name = "source_artifact_" + stem + "_" + str(id(path))
    loaded = types.ModuleType(name)
    loaded.__file__ = str(path)
    monkeypatch.setitem(sys.modules, name, loaded)
    exec(compile(source, str(path), "exec"), vars(loaded))
    return path, loaded


def facts_for(path, data):
    return next(
        facts for key, body, facts in module._SOURCE_ARTIFACTS if key == str(path) and body == data
    )


def test_fresh_entries_reuse_immutable_facts_but_not_mutable_lookup_maps(tmp_path, monkeypatch):
    path, loaded = fixture_module(tmp_path, monkeypatch)
    first, second = {}, {}
    module._source_function(loaded.probe, first)
    facts = facts_for(path, path.read_bytes())
    module._source_function(loaded.probe, second)
    assert facts_for(path, path.read_bytes()) is facts
    assert first[path][0] is not second[path][0] and first[path][1] is not second[path][1]
    assert first[path][0]["probe", 1] is second[path][0]["probe", 1]
    with pytest.raises(TypeError):
        facts[0][0] = ("poison", None)
    first[path][0]["probe", 1] = object()
    third = {}
    module._source_function(loaded.probe, third)
    assert third[path][0]["probe", 1] is second[path][0]["probe", 1]


def test_source_bytes_are_reread_and_restoring_bytes_reuses_correct_old_facts(
    tmp_path, monkeypatch
):
    path, loaded = fixture_module(tmp_path, monkeypatch)
    initial = path.read_bytes()
    module._source_function(loaded.probe, {})
    before = facts_for(path, initial)
    path.write_bytes(initial.replace(b"value=1", b"value=2"))
    with pytest.raises(RuntimeError, match="defaults"):
        module._source_function(loaded.probe, {})
    assert facts_for(path, path.read_bytes()) is not before
    path.write_bytes(initial)
    module._source_function(loaded.probe, {})
    assert facts_for(path, initial) is before


def test_unchanged_source_still_checks_in_place_live_default_mutation(tmp_path, monkeypatch):
    path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})
    facts = facts_for(path, path.read_bytes())
    loaded.probe.__kwdefaults__["cfg"]["a"].append(3)
    with pytest.raises(RuntimeError, match="defaults"):
        module._source_function(loaded.probe, {})
    assert facts_for(path, path.read_bytes()) is facts


def test_compile_failure_never_commits_an_artifact(tmp_path, monkeypatch):
    path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})
    old_root = module._SOURCE_ARTIFACTS
    path.write_text("def probe(:\n")
    with pytest.raises(SyntaxError):
        module._source_function(loaded.probe, {})
    assert module._SOURCE_ARTIFACTS is old_root


def test_missing_source_is_not_admitted_from_previous_cached_bytes(tmp_path, monkeypatch):
    path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})
    path.unlink()
    with pytest.raises(FileNotFoundError):
        module._source_function(loaded.probe, {})


@pytest.mark.parametrize("target", ["cache", "builder", "guard", "ast_walk", "compile"])
def test_poisoned_aliases_refuse_before_calling_unknown_objects(tmp_path, monkeypatch, target):
    _path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})  # Exercise both a filled cache and a hit attempt.
    calls = []

    class Actor:
        def __call__(self, *args, **kwargs):
            calls.append("call")

        def __iter__(self):
            calls.append("iter")
            return iter(())

        def __eq__(self, other):
            calls.append("eq")
            return False

    actor = Actor()
    if target == "cache":
        monkeypatch.setattr(module, "_SOURCE_ARTIFACTS", actor)
    elif target == "builder":
        monkeypatch.setattr(module, "_build_source_artifacts", actor)
    elif target == "guard":
        monkeypatch.setattr(module, "_source_artifact_guard", actor)
    elif target == "ast_walk":
        monkeypatch.setattr(module.ast, "walk", actor)
    else:
        monkeypatch.setattr(module, "compile", actor, raising=False)
    with pytest.raises(RuntimeError, match="source-artifact"):
        module._source_function(loaded.probe, {})
    assert calls == []


def test_in_place_builder_code_drift_and_ast_default_drift_reject(tmp_path, monkeypatch):
    _path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})

    def changed(path, data):
        raise AssertionError("must not execute altered builder")

    with monkeypatch.context() as patch:
        patch.setattr(module._build_source_artifacts, "__code__", changed.__code__)
        with pytest.raises(RuntimeError, match="helper drift"):
            module._source_function(loaded.probe, {})
    with monkeypatch.context() as patch:
        keywords = dict(module.ast.parse.__kwdefaults__)
        keywords["type_comments"] = True
        patch.setattr(module.ast.parse, "__kwdefaults__", keywords)
        with pytest.raises(RuntimeError, match="helper-default drift"):
            module._source_function(loaded.probe, {})


def test_custom_metaclass_equality_in_ast_defaults_is_not_called(tmp_path, monkeypatch):
    _path, loaded = fixture_module(tmp_path, monkeypatch)
    module._source_function(loaded.probe, {})
    calls = []

    class Meta(type):
        def __eq__(cls, other):
            calls.append("type_eq")
            return False

    class Actor(metaclass=Meta):
        pass

    keywords = dict(module.ast.parse.__kwdefaults__)
    keywords["feature_version"] = Actor()
    monkeypatch.setattr(module.ast.parse, "__kwdefaults__", keywords)
    with pytest.raises(RuntimeError, match="source-artifact helper default"):
        module._source_function(loaded.probe, {})
    assert calls == []


@pytest.mark.parametrize("field", ["_source_function", "_SOURCE_VALIDATOR"])
def test_entry_authenticates_validator_before_calling_it(monkeypatch, field):
    from astropy.cosmology import FlatLambdaCDM

    from rastropy import accelerate_cosmology

    calls = []

    def foreign(*args):
        calls.append("validator")

    monkeypatch.setattr(module, field, foreign)
    owner = accelerate_cosmology()
    with pytest.raises(RuntimeError, match="validator drift"):
        owner.__enter__()
    assert calls == [] and module._ACTIVE is None and not owner.entered
    assert all(name not in vars(FlatLambdaCDM) for name in module._METHODS.values())


def test_bound_is_fifo_and_oversized_sources_retain_uncached_validation(tmp_path, monkeypatch):
    paths = []
    for i in range(17):
        path, loaded = fixture_module(
            tmp_path, monkeypatch, f"def probe(value={i}):\n    return value\n", f"entry{i}"
        )
        paths.append(str(path))
        module._source_function(loaded.probe, {})
    assert len(module._SOURCE_ARTIFACTS) == 16
    assert [row[0] for row in module._SOURCE_ARTIFACTS] == paths[1:]
    root = module._SOURCE_ARTIFACTS
    source = "#" + "x" * (1 << 20) + "\ndef probe(value=3):\n    return value\n"
    _path, loaded = fixture_module(tmp_path, monkeypatch, source, "oversized")
    module._source_function(loaded.probe, {})
    assert module._SOURCE_ARTIFACTS is root


def test_fresh_process_records_cold_then_warm_facts_without_a_speed_claim():
    script = r"""
import hashlib,json,sys
import astropy.cosmology as original
from rastropy import accelerate_cosmology
from rastropy import _cosmology_scope as m
model=original.Planck18
assert m._SOURCE_ARTIFACTS == ()
with accelerate_cosmology() as first:
    pass
cold=m._SOURCE_ARTIFACTS
assert 0 < len(cold) <= 16
with accelerate_cosmology() as second:
    pass
warm=m._SOURCE_ARTIFACTS
assert warm is cold
assert first.restored and second.restored
assert original.Planck18 is model and 'rastropy.cosmology' not in sys.modules
print(json.dumps(dict(cold_source_paths=[r[0] for r in cold], warm_fact_identity_reused=True,
                     source_byte_lengths=[len(r[1]) for r in cold],
                     source_sha256=[hashlib.sha256(r[1]).hexdigest() for r in cold],
                     public_cosmology_calls_inside_owners=0, speed_claim=False)))
"""
    child = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script], capture_output=True, text=True
    )
    assert child.returncode == 0, child.stdout + child.stderr
    evidence = json.loads(child.stdout)
    assert evidence["warm_fact_identity_reused"] is True and evidence["speed_claim"] is False
    assert evidence["public_cosmology_calls_inside_owners"] == 0
    assert len(evidence["source_sha256"]) == len(evidence["cold_source_paths"])


def test_arithmetic_domain_snapshot_and_lifecycle_source_bodies_remain_unchanged():
    before = ast.parse((Path(__file__).parent / "fixtures/cosmology_scope209.py.txt").read_text())
    after = ast.parse(Path(module.__file__).read_text())

    def functions(tree):
        result = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                result[node.name] = node
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        result[node.name + "." + item.name] = item
        return result

    old, new = functions(before), functions(after)
    for name in old:
        if name not in ("_source_function", "_CosmologyScope._capture"):
            assert ast.dump(old[name], include_attributes=False) == ast.dump(
                new[name], include_attributes=False
            ), name


@pytest.mark.parametrize("name", ["ast", "builtins", "collections"])
@pytest.mark.parametrize("warm", [False, True])
def test_module_map_drift_refuses_cold_and_warm_before_unknown_callbacks(
    tmp_path, monkeypatch, name, warm
):
    _path, loaded = fixture_module(tmp_path, monkeypatch)
    if warm:
        module._source_function(loaded.probe, {})
    calls = []

    def trap(*args, **kwargs):
        calls.append("callback")
        raise AssertionError("foreign module helper called")

    foreign = types.ModuleType(name)
    foreign.deque = foreign.walk = foreign.parse = foreign.compile = trap
    original = sys.modules[name]
    failure = None
    try:
        sys.modules[name] = foreign
        try:
            module._source_function(loaded.probe, {})
        except RuntimeError as error:
            failure = str(error)
    finally:
        sys.modules[name] = original
    assert failure and "source-artifact binding/cache drift" in failure
    assert calls == []
